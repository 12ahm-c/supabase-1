"""Owner-scoped proposal decisions with fail-closed catalog enforcement."""

from __future__ import annotations

import json
import uuid

from app.core.exceptions import AppError
from app.core.security import parse_iso_utc, to_iso_utc, utc_now
from app.db.client import DatabaseClient
from app.modules.repairs.catalog_registry import APPROVED_REPAIRS
from app.modules.telemetry.device_status import device_connection_state


def _json_for_db(db: DatabaseClient, value):
    if db.is_postgres:
        from psycopg.types.json import Jsonb
        return Jsonb(value)
    return json.dumps(value, ensure_ascii=False)


def _camel(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        name = key.split("_")[0] + "".join(part.title() for part in key.split("_")[1:])
        if key.endswith("_at") and value:
            value = to_iso_utc(parse_iso_utc(value))
        if key == "acknowledged_risks":
            value = bool(value)
        if key in ("before_state", "after_state", "risks_displayed_snapshot") and isinstance(value, str) and key != "risks_displayed_snapshot":
            try: value = json.loads(value)
            except ValueError: pass
        result[name] = value
    return result


class RepairService:
    def __init__(self, db: DatabaseClient) -> None:
        self.db = db

    def _device(self, user_id: str) -> dict:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (user_id, self.db.bool_val(True))).fetchone()
        if row is None:
            raise AppError(404, "NOT_FOUND", "No linked device.")
        device = dict(row)
        device["derived_connection_state"] = device_connection_state(device)[0]
        return device

    def list(self, user_id: str, page: int, limit: int, status_filter: str | None):
        device = self._device(user_id)
        where, params = "device_id = ?", [device["id"]]
        if status_filter:
            where += " AND status = ?"; params.append(status_filter)
        with self.db.connection() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) AS n FROM repair_proposals WHERE {where}", tuple(params)).fetchone()["n"])
            rows = conn.execute(f"SELECT id, device_id, session_id, finding_id, action_key, title, what_will_change, why_proposed, risks_and_side_effects, status, created_at FROM repair_proposals WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
        return [_camel(dict(row)) for row in rows], {"page": page, "limit": limit, "total": total}

    def detail(self, user_id: str, proposal_id: str) -> dict:
        device = self._device(user_id)
        with self.db.connection() as conn:
            proposal = conn.execute("SELECT id, device_id, session_id, finding_id, action_key, title, what_will_change, why_proposed, risks_and_side_effects, status, created_at FROM repair_proposals WHERE id = ? AND device_id = ?", (proposal_id, device["id"])).fetchone()
            if proposal is None:
                raise AppError(404, "NOT_FOUND", "Repair proposal not found.")
            approval = conn.execute("SELECT id, proposal_id, user_id, decision, acknowledged_risks, risks_displayed_snapshot, decided_at FROM repair_approvals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            execution = conn.execute("SELECT id, proposal_id, approval_id, status, issued_at, executed_at, verified_at, verification_status, before_state, after_state, error_message FROM repair_executions WHERE proposal_id = ?", (proposal_id,)).fetchone()
        return {"proposal": _camel(dict(proposal)), "approval": _camel(dict(approval)) if approval else None, "execution": _camel(dict(execution)) if execution else None}

    def decide(self, user_id: str, proposal_id: str, decision: str, acknowledged: bool, note: str | None) -> dict:
        device = self._device(user_id)
        now = to_iso_utc(utc_now())
        with self.db.connection() as conn:
            proposal = conn.execute("SELECT * FROM repair_proposals WHERE id = ? AND device_id = ?", (proposal_id, device["id"])).fetchone()
            if proposal is None:
                raise AppError(404, "NOT_FOUND", "Repair proposal not found.")
            if proposal["status"] != "pending_approval":
                raise AppError(409, "INVALID_STATE", "A decision was already recorded for this proposal.")
            if decision == "approved" and not acknowledged:
                raise AppError(400, "VALIDATION_ERROR", "Risk acknowledgement is required before approval.", {"acknowledgedRisks": "must be true when approving"})
            catalog_entry = APPROVED_REPAIRS.get(proposal["action_key"])
            if decision == "approved" and (catalog_entry is None or catalog_entry.get("enabled") is not True):
                raise AppError(422, "INVALID_REPAIR_ACTION", "The repair action is not in the approved and tested catalog.")
            approval_id = str(uuid.uuid4())
            conn.execute("INSERT INTO repair_approvals (id, proposal_id, user_id, decision, acknowledged_risks, risks_displayed_snapshot, note, decided_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (approval_id, proposal_id, user_id, decision, self.db.bool_val(acknowledged), proposal["risks_and_side_effects"], note, now))
            if decision == "rejected":
                conn.execute("UPDATE repair_proposals SET status = ? WHERE id = ? AND status = ?", ("rejected", proposal_id, "pending_approval"))
                return {"proposalId": proposal_id, "approval": {"id": approval_id, "proposalId": proposal_id, "userId": user_id, "decision": decision, "risksDisplayedSnapshot": proposal["risks_and_side_effects"], "decidedAt": now}, "execution": None}
            execution_id = str(uuid.uuid4())
            online = device["derived_connection_state"] == "online"
            execution_status = "queued" if online else "waiting_for_agent"
            proposal_status = "queued_for_agent" if online else "approved"
            conn.execute("INSERT INTO repair_executions (id, proposal_id, approval_id, device_id, action_key, status, issued_at, verification_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (execution_id, proposal_id, approval_id, device["id"], proposal["action_key"], execution_status, now, "pending"))
            conn.execute("UPDATE repair_proposals SET status = ? WHERE id = ? AND status = ?", (proposal_status, proposal_id, "pending_approval"))
        return {"proposalId": proposal_id, "approval": {"id": approval_id, "proposalId": proposal_id, "userId": user_id, "decision": decision, "risksDisplayedSnapshot": proposal["risks_and_side_effects"], "decidedAt": now}, "execution": {"id": execution_id, "status": execution_status, "deviceConnectionState": device["derived_connection_state"]}}

    def pending_tasks(self, device_id: str) -> list[dict]:
        if not APPROVED_REPAIRS:
            return []
        with self.db.connection() as conn:
            device = conn.execute("SELECT * FROM devices WHERE id = ? AND is_active = ?", (device_id, self.db.bool_val(True))).fetchone()
            if device is None:
                return []
            online = device_connection_state(dict(device))[0] == "online"
            if online:
                conn.execute("UPDATE repair_executions SET status = ? WHERE device_id = ? AND status = ?", ("queued", device_id, "waiting_for_agent"))
                conn.execute("UPDATE repair_proposals SET status = ? WHERE device_id = ? AND status = ?", ("queued_for_agent", device_id, "approved"))
            rows = conn.execute("SELECT e.id, e.proposal_id, e.approval_id, e.action_key, e.issued_at, a.decided_at FROM repair_executions e JOIN repair_approvals a ON a.id = e.approval_id WHERE e.device_id = ? AND e.status IN ('queued','executing') AND a.decision = 'approved' ORDER BY e.issued_at", (device_id,)).fetchall()
            tasks = []
            for row in rows:
                action = APPROVED_REPAIRS.get(row["action_key"])
                if not action or action.get("enabled") is not True:
                    continue
                conn.execute("UPDATE repair_executions SET status = ? WHERE id = ? AND status = ?", ("executing", row["id"], "queued"))
                tasks.append({"executionId": row["id"], "proposalId": row["proposal_id"], "approvalId": row["approval_id"], "actionKey": row["action_key"], "verificationCheckKey": action["verificationCheckKey"], "approvedAt": to_iso_utc(parse_iso_utc(row["decided_at"])), "issuedAt": to_iso_utc(parse_iso_utc(row["issued_at"]))})
        return tasks

    def record_result(self, device_id: str, execution_id: str, payload: dict) -> dict:
        with self.db.connection() as conn:
            execution = conn.execute("SELECT * FROM repair_executions WHERE id = ? AND device_id = ?", (execution_id, device_id)).fetchone()
            if execution is None:
                raise AppError(404, "NOT_FOUND", "Repair execution not found.")
            if execution["proposal_id"] != payload["proposalId"] or execution["approval_id"] != payload["approvalId"]:
                raise AppError(403, "APPROVAL_REQUIRED", "The execution does not match the recorded approval.")
            approval = conn.execute("SELECT decision FROM repair_approvals WHERE id = ? AND proposal_id = ?", (payload["approvalId"], payload["proposalId"])).fetchone()
            if approval is None or approval["decision"] != "approved":
                raise AppError(403, "APPROVAL_REQUIRED", "An explicit approval is required.")
            catalog_entry = APPROVED_REPAIRS.get(payload["actionKey"])
            if catalog_entry is None or catalog_entry.get("enabled") is not True or execution["action_key"] != payload["actionKey"]:
                raise AppError(422, "INVALID_REPAIR_ACTION", "The repair action is not in the approved and tested catalog.")
            if execution["executed_at"] is not None:
                raise AppError(409, "DUPLICATE_EXECUTION", "A result is already recorded for this execution.")
            if execution["status"] != "executing":
                raise AppError(409, "INVALID_STATE", "Repair execution was not dispatched.")
            verification = payload["verification"]
            final_status = "completed" if payload["executionStatus"] == "succeeded" and verification["performed"] and verification["status"] != "failed" else "failed"
            conn.execute("UPDATE repair_executions SET status = ?, executed_at = ?, verified_at = ?, verification_status = ?, before_state = ?, after_state = ?, error_message = ? WHERE id = ? AND executed_at IS NULL", (final_status, to_iso_utc(parse_iso_utc(payload["executedAt"])), to_iso_utc(parse_iso_utc(verification["verifiedAt"])), verification["status"], _json_for_db(self.db, verification["beforeMetricsOrState"]), _json_for_db(self.db, verification["afterMetricsOrState"]), payload.get("errorMessage"), execution_id))
            conn.execute("UPDATE repair_proposals SET status = ? WHERE id = ?", (final_status, payload["proposalId"]))
        return {"executionId": execution_id, "recorded": True, "finalStatus": final_status}
