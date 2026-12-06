"""Owner-scoped diagnostic lifecycle and shared technician chat."""

from __future__ import annotations

from datetime import datetime
import json
import logging
import re
import uuid

from app.core.exceptions import AppError
from app.core.security import parse_iso_utc, to_iso_utc, utc_now
from app.db.client import DatabaseClient
from app.modules.diagnostics.check_catalog import APPROVED_CHECKS
from app.modules.diagnostics.context_builder import ContextBuilder
from app.modules.diagnostics.kb_repo import KnowledgeRepository
from app.modules.diagnostics.openai_adapter import AIProviderInterface, AIUnavailable
from app.modules.diagnostics.provider_factory import get_ai_provider
from app.modules.workspace.service import workspace_broker
from app.modules.workspace.actions import can_infer_folder_parent, parse_explicit_desktop_delete_request, parse_explicit_desktop_folder_request, prepare_action
from app.modules.telemetry.device_status import device_connection_state

logger = logging.getLogger(__name__)


def _version_tuple(value: object) -> tuple[int, ...]:
    if not isinstance(value, str):
        return (0,)
    try:
        return tuple(int(part) for part in value.split(".") if part.isdigit()) or (0,)
    except ValueError:
        return (0,)


def _json_for_db(db: DatabaseClient, value):
    if db.is_postgres:
        from psycopg.types.json import Jsonb
        return Jsonb(value)
    return json.dumps(value, ensure_ascii=False)


def _json_from_db(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return []
    return value if value is not None else []


def _camel(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        name = key.split("_")[0] + "".join(part.title() for part in key.split("_")[1:])
        if key.endswith("_at") and value:
            value = to_iso_utc(parse_iso_utc(value))
        result[name] = value
    return result


class DiagnosticService:
    def __init__(self, db: DatabaseClient) -> None:
        self.db = db

    def _device(self, user_id: str) -> dict:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1",
                (user_id, self.db.bool_val(True)),
            ).fetchone()
        if row is None:
            raise AppError(404, "NOT_FOUND", "No linked device.")
        return dict(row)

    def create(self, user_id: str, symptom: str | None, source: str) -> tuple[dict, int]:
        device = self._device(user_id)
        session_id, now = str(uuid.uuid4()), to_iso_utc(utc_now())
        state, _ = device_connection_state(device)
        checks = list(APPROVED_CHECKS.values())
        # Do not treat a recently seen device as live when product thresholds
        # are unresolved. The device status stored by the existing job/API is
        # the only approved source of the connection state here.
        tasks = [item for item in checks if item.get("enabled") is True and item.get("checkKey")]
        if state in ("offline", "stale"):
            session_status, code = "waiting_for_agent", 202
            summary = None if tasks else "لا توجد فحوصات معتمدة؛ لم تُرسل مهمة إلى Agent ولم يُجرَ فحص."
            message = "تم حفظ الطلب بانتظار اتصال Agent." if tasks else summary
        elif not tasks:
            session_status, code = "undetermined", 201
            summary = "لم تتوفر فحوصات تشخيص معتمدة لتشغيلها؛ لم يُجرَ فحص على الجهاز."
            message = summary
        else:
            session_status, code = "running", 201
            summary = None
            message = "تمت جدولة الفحص المعتمد."

        with self.db.connection() as conn:
            conn.execute(
                "INSERT INTO diagnostic_sessions (id, device_id, user_id, status, trigger_source, symptom_description, summary, created_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, device["id"], user_id, session_status, source, symptom, summary, now, now if session_status == "undetermined" else None),
            )
            for check in tasks:
                conn.execute(
                    "INSERT INTO diagnostic_tasks (id, session_id, device_id, check_key, parameters, status, issued_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (str(uuid.uuid4()), session_id, device["id"], check["checkKey"], _json_for_db(self.db, check.get("parameters", {})), "queued", now),
                )
        session = {"id": session_id, "deviceId": device["id"], "status": session_status, "triggerSource": source, "summary": summary, "createdAt": now, "completedAt": now if session_status == "undetermined" else None}
        return {"session": session, "deviceConnectionState": state, "statusMessage": message}, code

    def list(self, user_id: str, page: int, limit: int, status_filter: str | None) -> tuple[list[dict], dict]:
        device = self._device(user_id)
        where, params = "device_id = ? AND user_id = ?", [device["id"], user_id]
        if status_filter:
            where += " AND status = ?"; params.append(status_filter)
        with self.db.connection() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) AS n FROM diagnostic_sessions WHERE {where}", tuple(params)).fetchone()["n"])
            rows = conn.execute(f"SELECT id, device_id, status, trigger_source, summary, created_at, completed_at FROM diagnostic_sessions WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
        return [_camel(dict(row)) for row in rows], {"page": page, "limit": limit, "total": total}

    def detail(self, user_id: str, session_id: str) -> dict:
        device = self._device(user_id)
        with self.db.connection() as conn:
            session = conn.execute("SELECT id, device_id, status, trigger_source, summary, created_at, completed_at FROM diagnostic_sessions WHERE id = ? AND device_id = ? AND user_id = ?", (session_id, device["id"], user_id)).fetchone()
            if session is None:
                raise AppError(404, "NOT_FOUND", "Diagnostic session not found.")
            findings = conn.execute("SELECT * FROM diagnostic_findings WHERE session_id = ?", (session_id,)).fetchall()
            task_rows = conn.execute(
                "SELECT id, check_key, status, raw_findings, error_message, issued_at, observed_at "
                "FROM diagnostic_tasks WHERE session_id = ? ORDER BY issued_at, id",
                (session_id,),
            ).fetchall()
            proposals = conn.execute("SELECT id, device_id, session_id, finding_id, action_key, title, what_will_change, why_proposed, risks_and_side_effects, status, created_at FROM repair_proposals WHERE session_id = ? ORDER BY created_at", (session_id,)).fetchall()
        normalized_findings = []
        for row in findings:
            item = dict(row)
            for key in ("evidence", "checked_items", "unchecked_items"):
                item[key] = _json_from_db(item[key])
            normalized_findings.append(_camel(item))
        check_results = []
        for row in task_rows:
            item = dict(row)
            item["raw_findings"] = _json_from_db(item.get("raw_findings"))
            check_results.append(_camel(item))
        return {"session": _camel(dict(session)), "findings": normalized_findings, "checkResults": check_results, "repairProposals": [_camel(dict(row)) for row in proposals]}

    def pending_tasks(self, device_id: str) -> list[dict]:
        now = to_iso_utc(utc_now())
        with self.db.connection() as conn:
            rows = conn.execute("SELECT id, session_id, check_key, parameters, issued_at FROM diagnostic_tasks WHERE device_id = ? AND status IN ('queued','issued') ORDER BY issued_at, id", (device_id,)).fetchall()
            tasks = []
            for row in rows:
                approved = APPROVED_CHECKS.get(row["check_key"])
                if approved is None or approved.get("enabled") is not True:
                    continue
                conn.execute("UPDATE diagnostic_tasks SET status = ? WHERE id = ? AND status = ?", ("issued", row["id"], "queued"))
                tasks.append({"taskId": row["id"], "sessionId": row["session_id"], "checkKey": row["check_key"], "parameters": _json_from_db(row["parameters"]), "issuedAt": to_iso_utc(parse_iso_utc(row["issued_at"])) if row["issued_at"] else now})
        return tasks

    def record_result(self, device_id: str, task_id: str, payload: dict) -> dict:
        now = to_iso_utc(utc_now())
        approved = APPROVED_CHECKS.get(payload["checkKey"])
        if approved is None or approved.get("enabled") is not True:
            raise AppError(403, "FORBIDDEN", "The diagnostic check is not in the approved catalog.")
        with self.db.connection() as conn:
            task = conn.execute("SELECT * FROM diagnostic_tasks WHERE id = ? AND device_id = ?", (task_id, device_id)).fetchone()
            if task is None:
                raise AppError(404, "NOT_FOUND", "Diagnostic task not found.")
            if task["session_id"] != payload["sessionId"] or task["check_key"] != payload["checkKey"]:
                raise AppError(404, "NOT_FOUND", "Diagnostic task not found.")
            encoded = _json_for_db(self.db, payload.get("rawFindings", {}))
            if task["status"] == "completed" or task["status"] in ("failed", "unavailable"):
                existing = _json_from_db(task["raw_findings"])
                if task["status"] == payload["status"] and existing == payload.get("rawFindings", {}):
                    return {"taskId": task_id, "sessionId": task["session_id"], "recorded": True}
                raise AppError(409, "INVALID_STATE", "Diagnostic task result already recorded.")
            if task["status"] != "issued":
                raise AppError(409, "INVALID_STATE", "Diagnostic task is not issued.")
            conn.execute("UPDATE diagnostic_tasks SET status = ?, raw_findings = ?, error_message = ?, observed_at = ? WHERE id = ? AND device_id = ?", (payload["status"], encoded, payload.get("errorMessage"), payload["observedAt"], task_id, device_id))
            remaining = int(conn.execute("SELECT COUNT(*) AS n FROM diagnostic_tasks WHERE session_id = ? AND status IN ('queued','issued')", (task["session_id"],)).fetchone()["n"])
            if remaining == 0:
                incomplete = int(conn.execute("SELECT COUNT(*) AS n FROM diagnostic_tasks WHERE session_id = ? AND status IN ('failed','unavailable')", (task["session_id"],)).fetchone()["n"])
                summary = "لم تكتمل بعض الفحوصات المعتمدة؛ لا توجد أدلة كافية لتحديد السبب." if incomplete else "أُنجزت الفحوصات المعتمدة؛ لم تحدد الأدلة سبباً مؤكداً."
                conn.execute("UPDATE diagnostic_sessions SET status = ?, summary = ?, completed_at = ? WHERE id = ?", ("undetermined", summary, now, task["session_id"]))
        return {"taskId": task_id, "sessionId": task["session_id"], "recorded": True}


class ChatService:
    def __init__(self, db: DatabaseClient, provider: AIProviderInterface | None = None) -> None:
        self.db = db
        self.provider = provider or get_ai_provider()
        self.context = ContextBuilder(db)

    def sessions(self, user_id: str, page: int, limit: int) -> tuple[list[dict], dict]:
        with self.db.connection() as conn:
            total = int(conn.execute("SELECT COUNT(*) AS n FROM chat_sessions WHERE user_id = ?", (user_id,)).fetchone()["n"])
            rows = conn.execute("SELECT id, device_id, title, diagnostic_session_id, created_at, updated_at FROM chat_sessions WHERE user_id = ? ORDER BY updated_at DESC LIMIT ? OFFSET ?", (user_id, limit, (page - 1) * limit)).fetchall()
        return [_camel(dict(row)) for row in rows], {"page": page, "limit": limit, "total": total}

    def create_session(self, user_id: str, title: str | None, diagnostic_session_id: str | None) -> dict:
        now, session_id = to_iso_utc(utc_now()), str(uuid.uuid4())
        with self.db.connection() as conn:
            device = conn.execute("SELECT id FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (user_id, self.db.bool_val(True))).fetchone()
            if diagnostic_session_id:
                owned = conn.execute("SELECT id, device_id FROM diagnostic_sessions WHERE id = ? AND user_id = ?", (diagnostic_session_id, user_id)).fetchone()
                if owned is None or device is None or owned["device_id"] != device["id"]:
                    raise AppError(404, "NOT_FOUND", "Diagnostic session not found.")
            conn.execute("INSERT INTO chat_sessions (id, user_id, device_id, title, diagnostic_session_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (session_id, user_id, device["id"] if device else None, title or "محادثة جديدة", diagnostic_session_id, now, now))
        return {"id": session_id, "deviceId": device["id"] if device else None, "title": title or "محادثة جديدة", "diagnosticSessionId": diagnostic_session_id, "createdAt": now, "updatedAt": now}

    def messages(self, user_id: str, session_id: str, page: int, limit: int) -> tuple[list[dict], dict]:
        with self.db.connection() as conn:
            owned = conn.execute("SELECT id FROM chat_sessions WHERE id = ? AND user_id = ?", (session_id, user_id)).fetchone()
            if owned is None:
                raise AppError(404, "NOT_FOUND", "Chat session not found.")
            total = int(conn.execute("SELECT COUNT(*) AS n FROM chat_messages WHERE session_id = ?", (session_id,)).fetchone()["n"])
            rows = conn.execute("SELECT * FROM chat_messages WHERE session_id = ? ORDER BY created_at, id LIMIT ? OFFSET ?", (session_id, limit, (page - 1) * limit)).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            structured_data = _json_from_db(item.pop("structured_data", None))
            item["diagnosis"] = structured_data if isinstance(structured_data, dict) and structured_data else None
            item["checked_items"] = _json_from_db(item["checked_items"])
            item["unchecked_items"] = _json_from_db(item["unchecked_items"])
            output.append(_camel(item))
        return output, {"page": page, "limit": limit, "total": total}

    def send(self, user_id: str, session_id: str, content: str, on_content_chunk=None) -> dict:
        context = self.context.build(user_id, session_id)
        user_id_message, now = str(uuid.uuid4()), to_iso_utc(utc_now())
        with self.db.connection() as conn:
            conn.execute("INSERT INTO chat_messages (id, session_id, role, content, confidence_level, checked_items, unchecked_items, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (user_id_message, session_id, "user", content, None, _json_for_db(self.db, []), _json_for_db(self.db, []), now))
            conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ? AND user_id = ?", (now, session_id, user_id))
        workspace_results = None
        workspace_search_task_id = None
        action_proposal = None
        try:
            # Use the provider's strict structured response. Some OpenAI-compatible
            # providers return incomplete JSON when streaming structured output, even
            # though their non-streaming structured endpoint works reliably.
            answer = self.provider.respond(content, context)
            explicit_action = parse_explicit_desktop_delete_request(content) or parse_explicit_desktop_folder_request(content)
            if explicit_action:
                answer.update(explicit_action)
            intent = answer.get("intent", "conversation")
            if intent == "computer_action":
                action_type = answer.get("actionType")
                needs_clarification = answer.get("needsClarification") is True
                if needs_clarification and can_infer_folder_parent(action_type, answer.get("actionTarget", ""), answer.get("actionDestination", ""), answer.get("actionName", ""), content):
                    needs_clarification = False
                if needs_clarification or action_type in {None, "none"}:
                    answer["intent"] = "conversation"
                    answer["presentation"] = "conversation"
                    answer["probableIssue"] = ""
                    answer["evidence"] = []
                    answer["possibleCauses"] = []
                    answer["suggestedSolutions"] = []
                    answer["confidenceLevel"] = "undetermined"
                else:
                    action_payload, action_label = prepare_action(
                        action_type,
                        answer.get("actionTarget", ""),
                        answer.get("actionDestination", ""),
                        answer.get("actionName", ""),
                        answer.get("actionCommand", ""),
                        content,
                    )
                    with self.db.connection() as conn:
                        device = conn.execute("SELECT id, agent_version FROM devices WHERE user_id=? AND is_active=? LIMIT 1", (user_id, self.db.bool_val(True))).fetchone()
                    if device is None:
                        raise AppError(409, "DEVICE_NOT_LINKED", "Connect a computer before running an action.")
                    if _version_tuple(device["agent_version"]) < (1, 0, 15):
                        raise AppError(409, "AGENT_UPDATE_REQUIRED", "Update the computer assistant to version 1.0.15 before running actions.")
                    task = workspace_broker.propose_action(str(device["id"]), action_type, action_payload)
                    action_proposal = {"actionId": task["taskId"], **action_payload, "label": action_label, "reason": str(answer.get("actionReason", ""))[:400], "status": "awaiting_approval"}
                    answer["intent"] = "conversation"
                    answer["presentation"] = "conversation"
                    answer["probableIssue"] = ""
                    answer["evidence"] = []
                    answer["possibleCauses"] = []
                    answer["suggestedSolutions"] = []
                    answer["confidenceLevel"] = "undetermined"
                    answer["content"] = (
                        "حضّرت الإجراء المطلوب. راجع تفاصيله أدناه؛ لن يُنفّذ إلا بعد موافقتك."
                        if re.search(r"[\u0600-\u06ff]", content)
                        else "I prepared the requested action. Review the details below; it will run only after you approve it."
                    )
            if intent == "search_files":
                query = answer.get("searchQuery")
                query = query.strip()[:160] if isinstance(query, str) else ""
                if not query:
                    query = content[:160]
                mode = answer.get("searchMode", "name")
                if mode not in {"name", "content", "project"}:
                    mode = "name"
                with self.db.connection() as conn:
                    device = conn.execute("SELECT id, agent_version FROM devices WHERE user_id=? AND is_active=? LIMIT 1", (user_id, self.db.bool_val(True))).fetchone()
                if device is None:
                    raise AppError(409, "DEVICE_NOT_LINKED", "Connect a computer before searching its files.")
                if _version_tuple(device["agent_version"]) < (1, 0, 12):
                    raise AppError(409, "AGENT_UPDATE_REQUIRED", "Update the computer assistant to version 1.0.12 before searching files.")
                task = workspace_broker.request_search(str(device["id"]), query, mode)
                workspace_search_task_id = task["taskId"]
                completed_task = workspace_broker.wait(workspace_search_task_id, timeout=150)
                if completed_task["status"] == "completed":
                    workspace_results = completed_task.get("result") or {"items": []}
                else:
                    workspace_results = {"items": [], "error": (completed_task.get("result") or {}).get("error", "The computer assistant could not complete the search.")}
                followup_context = {**context, "workspaceSearchResults": workspace_results}
                answer = self.provider.respond(content, followup_context)
                answer["intent"] = "conversation"
        except AIUnavailable as exc:
            logger.error("AI provider request failed: %s", str(exc))
            reason = str(exc).lower()
            if "quota" in reason or "rate limit" in reason:
                message = "وصل المساعد إلى حد الاستخدام أو المعدل الحالي. انتظر قليلاً ثم أعد المحاولة أو تحقق من حصة حساب المزود."
            elif "free tier is not available" in reason or "billing" in reason:
                message = "يتطلب حساب مزود الذكاء الاصطناعي فوترة لهذا الطلب. لم يتم تفعيلها؛ تحقق من إتاحة النموذج لحسابك."
            elif "connection" in reason or "timeout" in reason:
                message = "تعذر الاتصال بخدمة الذكاء الاصطناعي. تحقق من اتصال Backend بالإنترنت ثم أعد المحاولة."
            elif "key was rejected" in reason:
                message = "رفض مزود الذكاء الاصطناعي المفتاح. تحقق من صحة المفتاح وإعدادات حسابه."
            elif "not configured" in reason or "not installed" in reason:
                message = "مزود الذكاء الاصطناعي غير مهيأ على الخادم."
            else:
                message = "تعذر الحصول على رد صالح من خدمة الذكاء الاصطناعي. حاول مرة أخرى لاحقاً."
            raise AppError(503, "AI_UNAVAILABLE", message) from exc
        checked, unchecked = answer.get("checkedItems", []), answer.get("uncheckedItems", [])
        if not isinstance(checked, list) or not isinstance(unchecked, list):
            raise AppError(503, "AI_UNAVAILABLE", "تعذر التحقق من استجابة المساعد.")
        confidence = answer.get("confidenceLevel", "undetermined")
        if confidence not in {"confirmed", "high", "medium", "low", "undetermined"}:
            raise AppError(503, "AI_UNAVAILABLE", "تعذر التحقق من استجابة المساعد.")
        findings = context.get("recentFindings", [])
        has_confirmed_finding = any(
            finding.get("classification") == "confirmed_issue"
            for finding in findings
            if isinstance(finding, dict)
        )
        approved_checked = {item for finding in findings for item in finding.get("checked_items", []) if isinstance(item, str)}
        approved_unchecked = {item for finding in findings for item in finding.get("unchecked_items", []) if isinstance(item, str)}
        checked = [item for item in checked if isinstance(item, str) and item in approved_checked]
        unchecked = [item for item in unchecked if isinstance(item, str) and item in approved_unchecked]
        evidence = answer.get("evidence", [])
        if not isinstance(evidence, list) or not all(isinstance(item, str) for item in evidence):
            raise AppError(503, "AI_UNAVAILABLE", "تعذر التحقق من أدلة المساعد.")
        if not findings and not evidence:
            confidence = "undetermined"
        elif confidence in {"confirmed", "high"} and not has_confirmed_finding:
            confidence = "medium"
        answer_text = self._format_answer(answer, confidence, evidence)
        diagnosis = self._build_diagnosis_payload(answer, confidence, evidence, checked, unchecked, context) if workspace_results is None and action_proposal is None else None
        freshness_note = self._freshness_note(context) if workspace_results is None and action_proposal is None else None
        if freshness_note:
            answer_text = freshness_note + "\n\n" + answer_text
        command_pattern = re.compile(r"(?im)^\s*(?:powershell|pwsh|cmd(?:\.exe)?|reg(?:\.exe)?|sc(?:\.exe)?|net(?:\.exe)?|winget|choco|sfc|dism)\b")
        if "```" in answer_text or command_pattern.search(answer_text) or "sudo " in answer_text.lower() or "set-itemproperty" in answer_text.lower():
            raise AppError(503, "AI_UNAVAILABLE", "تعذر التحقق من استجابة المساعد.")
        assistant_id, created = str(uuid.uuid4()), to_iso_utc(utc_now())
        stored_answer_text = "File search results are only shown immediately and are not stored for privacy. Run the search again to retrieve them." if workspace_results is not None else "A computer action was proposed. Its exact details are shown only in the active conversation." if action_proposal is not None else answer_text
        with self.db.connection() as conn:
            conn.execute("INSERT INTO chat_messages (id, session_id, role, content, confidence_level, structured_data, checked_items, unchecked_items, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (assistant_id, session_id, "assistant", stored_answer_text, confidence, _json_for_db(self.db, diagnosis or {}), _json_for_db(self.db, [] if workspace_results is not None else checked), _json_for_db(self.db, [] if workspace_results is not None else unchecked), created))
            conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ? AND user_id = ?", (created, session_id, user_id))
        if on_content_chunk and answer.get("intent", "conversation") == "conversation":
            # The structured answer is complete, validated and stored. Deliver it in
            # short pieces so the chat stays progressive without exposing partial JSON.
            words = re.findall(r"\S+\s*", answer_text)
            for index in range(0, len(words), 3):
                on_content_chunk("".join(words[index:index + 3]))
        return {
            "userMessage": {"id": user_id_message, "sessionId": session_id, "role": "user", "content": content, "createdAt": now},
            "assistantMessage": {"id": assistant_id, "sessionId": session_id, "role": "assistant", "content": answer_text, "confidenceLevel": confidence, "diagnosis": diagnosis, "checkedItems": [] if workspace_results is not None or action_proposal is not None else checked, "uncheckedItems": [] if workspace_results is not None or action_proposal is not None else unchecked, "workspaceResults": workspace_results, "workspaceSearchTaskId": workspace_search_task_id, "actionProposal": action_proposal, "suggestedDiagnosticSessionId": None, "suggestedProposalId": None, "createdAt": created},
        }

    @staticmethod
    def _build_diagnosis_payload(answer: dict, confidence: str, evidence: list[str], checked: list[str], unchecked: list[str], context: dict) -> dict | None:
        presentation = answer.get("presentation", "conversation")
        if presentation not in {"diagnosis", "metrics", "processes"}:
            return None
        causes = answer.get("possibleCauses", [])
        solutions = answer.get("suggestedSolutions", [])
        issue = answer.get("probableIssue")
        if not (issue or evidence or causes or solutions):
            return None

        metric = context.get("latestMetric")
        metric_payload = None
        if isinstance(metric, dict):
            observed_at = metric.get("occurred_at")
            if isinstance(observed_at, datetime):
                observed_at = to_iso_utc(parse_iso_utc(observed_at))
            metric_payload = {
                "observedAt": observed_at,
                "cpuPercent": metric.get("cpu_percent"),
                "ramPercent": metric.get("ram_percent"),
                "ramUsedMb": metric.get("ram_used_mb"),
                "ramTotalMb": metric.get("ram_total_mb"),
                "storageUsedPercent": metric.get("storage_used_percent"),
                "storageFreeGb": metric.get("storage_free_gb"),
                "batteryPercent": metric.get("battery_percent"),
                "batteryStatus": metric.get("battery_status", "unavailable"),
                "temperatureC": metric.get("temperature_c"),
                "temperatureStatus": metric.get("temperature_status", "unavailable"),
            }

        recent_checks = context.get("recentAgentChecks", [])
        latest_check = recent_checks[0] if recent_checks and isinstance(recent_checks[0], dict) else None
        measurements = latest_check.get("measurements") if latest_check else None
        snapshot = None
        if isinstance(measurements, dict):
            def process_sample(key: str) -> list[dict]:
                candidates = measurements.get(key)
                if not isinstance(candidates, list):
                    return []
                output = []
                for process in candidates[:5]:
                    if not isinstance(process, dict):
                        continue
                    pid, name = process.get("pid"), process.get("name")
                    cpu_value, memory_value = process.get("cpuPercent"), process.get("memoryPercent")
                    if not isinstance(pid, int) or not isinstance(name, str):
                        continue
                    if not isinstance(cpu_value, (int, float)) or not isinstance(memory_value, (int, float)):
                        continue
                    output.append({"pid": pid, "name": name[:120], "cpuPercent": float(cpu_value), "memoryPercent": float(memory_value)})
                return output

            snapshot = {
                "observedAt": latest_check.get("observedAt"),
                "topCpuProcesses": process_sample("topCpuProcesses"),
                "topMemoryProcesses": process_sample("topMemoryProcesses"),
            }

        formatted = ChatService._format_answer(answer, confidence, evidence)
        structured_sections = 3 + int(isinstance(causes, list) and bool(causes)) + int(isinstance(solutions, list) and bool(solutions))
        formatted_parts = formatted.split("\n\n")
        explanation = "\n\n".join(formatted_parts[structured_sections:]).strip()
        return {
            "presentation": presentation,
            "problem": issue if isinstance(issue, str) else "",
            "confidenceLevel": confidence,
            "evidence": evidence,
            "possibleCauses": [value for value in causes if isinstance(value, str)] if isinstance(causes, list) else [],
            "suggestedSolutions": [value for value in solutions if isinstance(value, str)] if isinstance(solutions, list) else [],
            "checkedItems": checked,
            "uncheckedItems": unchecked,
            "explanation": explanation,
            "metrics": metric_payload,
            "metricHistory": [
                item for item in context.get("recentMetricHistory", [])[:12]
                if isinstance(item, dict)
            ],
            "computerSnapshot": snapshot,
            "deviceStatus": context.get("deviceStatus"),
        }

    @staticmethod
    def _format_answer(answer: dict, confidence: str, evidence: list[str]) -> str:
        """Keep the diagnostic fields visible in the existing chat contract."""
        issue = answer.get("probableIssue")
        causes = answer.get("possibleCauses", [])
        solutions = answer.get("suggestedSolutions", [])
        structured = bool(issue or evidence or causes or solutions)
        if not structured:
            return answer["content"]

        confidence_labels = {
            "confirmed": "مؤكدة بنتائج الفحص",
            "high": "مرتفعة",
            "medium": "متوسطة",
            "low": "منخفضة",
            "undetermined": "غير محددة",
        }
        sections = [f"المشكلة المحتملة: {issue or 'لم تتحدد بعد.'}"]
        sections.append("الأدلة: " + ("؛ ".join(evidence) if evidence else "لا توجد أدلة كافية حالياً."))
        sections.append(f"درجة الثقة: {confidence_labels.get(confidence, 'غير محددة')}")
        if isinstance(causes, list) and causes:
            sections.append("الأسباب المحتملة: " + "؛ ".join(str(item) for item in causes if isinstance(item, str)))
        if isinstance(solutions, list) and solutions:
            sections.append("الحلول المقترحة: " + "؛ ".join(str(item) for item in solutions if isinstance(item, str)))
        explanation = answer.get("content")
        if isinstance(explanation, str) and explanation.strip():
            # The server owns the confidence field. Do not let a second
            # confidence label embedded in model prose contradict validation.
            explanation = re.sub(
                r"(?im)^\s*(?:confidence|درجة\s+الثقة)\s*[:：].*$",
                "",
                explanation,
            )
            if explanation.strip():
                sections.append(explanation.strip())
        return "\n\n".join(sections)

    @staticmethod
    def _freshness_note(context: dict) -> str | None:
        """Render backend-owned connection freshness so the model cannot overstate it."""
        status = context.get("deviceStatus")
        if not isinstance(status, dict):
            return None
        state = status.get("connectionState", "unknown")
        labels = {"online": "متصل حسب حالة Backend", "offline": "غير متصل", "stale": "حالة الاتصال أو البيانات قديمة/غير مؤكدة"}
        age = status.get("latestMeasurementAgeSeconds")
        measurement = context.get("latestMetric") or {}
        measured_at = measurement.get("occurred_at") if isinstance(measurement, dict) else None
        sync_at = status.get("lastSyncAt")
        details = [f"حالة الجهاز: {labels.get(state, 'غير معروفة')}."]
        if measured_at:
            age_text = f" عمر آخر قياس المحسوب عند إعداد الرد {age} ثانية." if isinstance(age, int) else ""
            details.append(f"آخر قياس مسجل: {measured_at}.{age_text}")
        else:
            details.append("لا يوجد قياس مسجل.")
        details.append(f"آخر مزامنة: {sync_at or 'غير متوفرة'}.")
        return "بيانات الاتصال والحداثة من Backend: " + " ".join(details)


class KnowledgeService:
    def __init__(self, db: DatabaseClient) -> None:
        self.repo = KnowledgeRepository(db)

    def get(self, article_id: str) -> dict:
        row = self.repo.get(article_id)
        if row is None:
            raise AppError(404, "NOT_FOUND", "Knowledge article not found.")
        return _camel(row)
