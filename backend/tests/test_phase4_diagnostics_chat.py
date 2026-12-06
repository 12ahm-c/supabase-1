"""Phase 4 API tests for content-gated diagnostics and owner-scoped chat."""

import uuid

from app.db.client import get_db_client
from tests.test_telemetry_sync import _link_device, _register_user


def _linked(client, email: str):
    token = _register_user(client, email)
    device_id, device_token = _link_device(client, token)
    return token, device_id, device_token


def _headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_diagnostic_request_waits_for_offline_agent(client):
    token, _, _ = _linked(client, "phase4-offline@example.com")
    response = client.post(
        "/v1/diagnostics/sessions",
        headers=_headers(token),
        json={"source": "manual_user_request", "symptomDescription": "fixture symptom"},
    )
    assert response.status_code == 202
    data = response.json()["data"]
    assert data["session"]["status"] == "waiting_for_agent"
    assert data["deviceConnectionState"] == "offline"
    detail = client.get(f"/v1/diagnostics/sessions/{data['session']['id']}", headers=_headers(token))
    assert detail.status_code == 200 and detail.json()["data"]["findings"] == []


def test_approved_computer_snapshot_is_queued_until_agent_returns_evidence(client):
    token, device_id, device_token = _linked(client, "phase4-snapshot@example.com")
    response = client.post("/v1/diagnostics/sessions", headers=_headers(token), json={"source": "manual_user_request"})
    assert response.status_code == 202
    session = response.json()["data"]["session"]
    assert session["status"] == "waiting_for_agent"
    assert session["summary"] is None
    pending = client.get("/v1/agent/tasks/pending", headers={"Authorization": f"Bearer {device_token}", "X-Device-Id": device_id})
    assert pending.status_code == 200
    tasks = pending.json()["data"]["diagnosticTasks"]
    assert len(tasks) == 1
    assert tasks[0]["checkKey"] == "computer_snapshot"
    assert tasks[0]["parameters"] == {}

def test_chat_history_is_owner_scoped_and_unconfigured_provider_fails_closed(client):
    token_a, _, _ = _linked(client, "phase4-chat-a@example.com")
    token_b, _, _ = _linked(client, "phase4-chat-b@example.com")
    created = client.post("/v1/chat/sessions", headers=_headers(token_a), json={"title": "Test session"})
    assert created.status_code == 201
    session_id = created.json()["data"]["id"]

    hidden = client.get(f"/v1/chat/sessions/{session_id}/messages", headers=_headers(token_b))
    assert hidden.status_code == 404
    unavailable = client.post(f"/v1/chat/sessions/{session_id}/messages", headers=_headers(token_a), json={"content": "Explain current status"})
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "AI_UNAVAILABLE"
    messages = client.get(f"/v1/chat/sessions/{session_id}/messages", headers=_headers(token_a))
    assert messages.status_code == 200
    assert [item["role"] for item in messages.json()["data"]] == ["user"]


def test_chat_rejects_unlinked_device_with_contract_error(client):
    token = _register_user(client, "phase4-chat-unlinked@example.com")
    created = client.post("/v1/chat/sessions", headers=_headers(token), json={})
    session_id = created.json()["data"]["id"]
    response = client.post(f"/v1/chat/sessions/{session_id}/messages", headers=_headers(token), json={"content": "Check my computer"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DEVICE_NOT_LINKED"


def test_agent_diagnostic_result_is_owner_checked_and_idempotent(client, monkeypatch):
    from app.modules.diagnostics import check_catalog
    monkeypatch.setitem(check_catalog.APPROVED_CHECKS, "MOCK_FIXTURE_approved_check", {"enabled": True})
    token, device_id, device_token = _linked(client, "phase4-agent-result@example.com")
    created = client.post("/v1/diagnostics/sessions", headers=_headers(token), json={"source": "manual_user_request"})
    session_id = created.json()["data"]["session"]["id"]
    task_id = str(uuid.uuid4())
    with get_db_client().connection() as conn:
        conn.execute("UPDATE diagnostic_sessions SET status = 'running' WHERE id = ?", (session_id,))
        conn.execute("INSERT INTO diagnostic_tasks (id,session_id,device_id,check_key,parameters,status,issued_at) VALUES (?,?,?,?,?,?,?)", (task_id, session_id, device_id, "MOCK_FIXTURE_approved_check", "{}", "queued", "2026-12-04T10:00:00Z"))
    agent_headers = {"Authorization": f"Bearer {device_token}", "X-Device-Id": device_id}
    pending = client.get("/v1/agent/tasks/pending", headers=agent_headers)
    assert pending.status_code == 200
    assert pending.json()["data"]["diagnosticTasks"][0]["taskId"] == task_id
    payload = {"sessionId": session_id, "checkKey": "MOCK_FIXTURE_approved_check", "status": "completed", "observedAt": "2026-12-04T10:01:00Z", "rawFindings": {"fixture": "MOCK_FIXTURE"}}
    first = client.post(f"/v1/agent/tasks/{task_id}/diagnostic-result", headers=agent_headers, json=payload)
    second = client.post(f"/v1/agent/tasks/{task_id}/diagnostic-result", headers=agent_headers, json=payload)
    assert first.status_code == second.status_code == 200
    assert second.json()["data"]["recorded"] is True


def test_agent_cannot_submit_a_result_for_an_unapproved_check(client):
    token, device_id, device_token = _linked(client, "phase4-unapproved-result@example.com")
    response = client.post("/v1/agent/tasks/unissued-task/diagnostic-result", headers={"Authorization": f"Bearer {device_token}", "X-Device-Id": device_id}, json={"sessionId": str(uuid.uuid4()), "checkKey": "unapproved", "status": "completed", "observedAt": "2026-12-04T10:00:00Z", "rawFindings": {}})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_openai_provider_requires_key_and_uses_strict_structured_output():
    import json
    import httpx
    import pytest
    from app.core.config import Settings
    from app.modules.diagnostics.openai_adapter import AIUnavailable, OpenAIAdapter

    with pytest.raises(AIUnavailable):
        OpenAIAdapter(Settings(OPENAI_API_KEY="")).respond("hello", {})
    request_capture = {}
    def handler(request):
        request_capture["payload"] = json.loads(request.content)
        output = {"presentation": "conversation", "probableIssue": "", "evidence": [], "possibleCauses": [], "suggestedSolutions": [], "content": "لم تتوفر أدلة كافية.", "confidenceLevel": "undetermined", "checkedItems": [], "uncheckedItems": []}
        return httpx.Response(200, json={"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(output)}]}]})
    provider = OpenAIAdapter(Settings(OPENAI_API_KEY="test-only", OPENAI_MODEL="test-model"), httpx.MockTransport(handler))
    answer = provider.respond("fixture question", {"latestMetric": None})
    assert answer["confidenceLevel"] == "undetermined"
    assert request_capture["payload"]["store"] is False
    assert request_capture["payload"]["text"]["format"]["strict"] is True
    assert "presentation" in request_capture["payload"]["text"]["format"]["schema"]["required"]


def test_chat_service_does_not_claim_confidence_or_checks_without_findings(client):
    from app.modules.diagnostics.service import ChatService

    class Provider:
        def respond(self, _message, _context):
            return {"content": "MOCK_FIXTURE explanation", "confidenceLevel": "high", "checkedItems": ["invented check"], "uncheckedItems": ["invented check"]}

    token, _, _ = _linked(client, "phase4-chat-filter@example.com")
    session = client.post("/v1/chat/sessions", headers=_headers(token), json={}).json()["data"]
    result = ChatService(get_db_client(), Provider()).send(_user_id(client, token), session["id"], "MOCK_FIXTURE question")
    assistant = result["assistantMessage"]
    assert assistant["confidenceLevel"] == "undetermined"
    assert assistant["checkedItems"] == []
    assert assistant["uncheckedItems"] == []
    assert assistant.get("diagnosis") is None


def test_chat_visual_presentation_is_selected_by_answer_context(client):
    from app.modules.diagnostics.service import ChatService

    class Provider:
        def respond(self, _message, _context):
            return {
                "presentation": "metrics",
                "content": "Here are the requested measurements.",
                "probableIssue": "No issue inferred",
                "evidence": ["CPU measurement is available."],
                "confidenceLevel": "low",
                "possibleCauses": [],
                "suggestedSolutions": [],
                "checkedItems": [],
                "uncheckedItems": [],
            }

    token, _, _ = _linked(client, "phase4-chat-metrics-view@example.com")
    session = client.post("/v1/chat/sessions", headers=_headers(token), json={}).json()["data"]
    result = ChatService(get_db_client(), Provider()).send(_user_id(client, token), session["id"], "Show measurements")
    diagnosis = result["assistantMessage"]["diagnosis"]
    assert diagnosis["presentation"] == "metrics"
    assert diagnosis["evidence"] == ["CPU measurement is available."]
    assert diagnosis["deviceStatus"]["connectionState"] == "offline"
    persisted = client.get(f"/v1/chat/sessions/{session['id']}/messages", headers=_headers(token)).json()["data"]
    assert persisted[-1]["diagnosis"]["presentation"] == "metrics"


def test_chat_context_limits_findings_to_the_linked_diagnostic_session(client):
    from app.modules.diagnostics.context_builder import ContextBuilder

    token, device_id, _ = _linked(client, "phase4-context-scope@example.com")
    user_id = _user_id(client, token)
    first = client.post("/v1/diagnostics/sessions", headers=_headers(token), json={"source": "manual_user_request"}).json()["data"]["session"]["id"]
    second = client.post("/v1/diagnostics/sessions", headers=_headers(token), json={"source": "manual_user_request"}).json()["data"]["session"]["id"]
    with get_db_client().connection() as conn:
        conn.execute(
            "INSERT INTO diagnostic_findings (id,session_id,classification,confidence_level,title,explanation,evidence,checked_items,unchecked_items) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), first, "recommendation", "low", "MOCK_FIXTURE linked", "MOCK_FIXTURE evidence", "[]", '["approved check"]', "[]"),
        )
        conn.execute(
            "INSERT INTO diagnostic_findings (id,session_id,classification,confidence_level,title,explanation,evidence,checked_items,unchecked_items) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), second, "recommendation", "low", "MOCK_FIXTURE other", "MOCK_FIXTURE other evidence", "[]", '["other check"]', "[]"),
        )
    chat = client.post("/v1/chat/sessions", headers=_headers(token), json={"diagnosticSessionId": first}).json()["data"]
    context = ContextBuilder(get_db_client()).build(user_id, chat["id"])
    assert context["diagnosticSessionId"] == first
    assert [finding["title"] for finding in context["recentFindings"]] == ["MOCK_FIXTURE linked"]
    assert context["deviceStatus"]["connectionState"] == "offline"
    assert context["deviceStatus"]["lastSeenAt"] is None
    assert context["deviceStatus"]["latestMeasurementAgeSeconds"] is None


def test_chat_server_freshness_and_confidence_override_model_claims():
    from app.modules.diagnostics.service import ChatService

    freshness = ChatService._freshness_note({
        "deviceStatus": {
            "connectionState": "stale",
            "lastSyncAt": "2026-12-05T10:00:00Z",
            "latestMeasurementAgeSeconds": 3600,
        },
        "latestMetric": {"occurred_at": "2026-12-05T09:00:00Z"},
    })
    assert freshness is not None
    assert "قديمة/غير مؤكدة" in freshness
    assert "3600 ثانية" in freshness
    answer = ChatService._format_answer({
        "content": "Explanation.\nConfidence: high\nدرجة الثقة: مرتفعة",
        "probableIssue": "No confirmed issue",
        "possibleCauses": [],
        "suggestedSolutions": [],
    }, "medium", [])
    assert "Confidence: high" not in answer
    assert "درجة الثقة: مرتفعة" not in answer


def test_knowledge_api_exposes_only_explicitly_approved_persisted_articles(client, monkeypatch):
    from app.modules.diagnostics import kb_repo

    token, _, _ = _linked(client, "phase4-knowledge-gate@example.com")
    approved_id, unapproved_id = str(uuid.uuid4()), str(uuid.uuid4())
    with get_db_client().connection() as conn:
        for article_id, slug in ((approved_id, "approved-fixture"), (unapproved_id, "unapproved-fixture")):
            conn.execute(
                "INSERT INTO knowledge_articles (id,slug,title,category,symptoms_summary,diagnostic_guidance,safe_solutions_summary,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (article_id, slug, "MOCK_FIXTURE title", "MOCK_FIXTURE", "MOCK_FIXTURE", "MOCK_FIXTURE", "MOCK_FIXTURE", "2026-12-04T10:00:00Z"),
            )
    monkeypatch.setattr(kb_repo, "APPROVED_ARTICLE_IDS", frozenset({approved_id}))
    headers = _headers(token)
    approved = client.get(f"/v1/knowledge-articles/{approved_id}", headers=headers)
    unapproved = client.get(f"/v1/knowledge-articles/{unapproved_id}", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["data"]["title"] == "MOCK_FIXTURE title"
    assert unapproved.status_code == 404


def _user_id(client, token: str) -> str:
    response = client.get("/v1/auth/me", headers=_headers(token))
    assert response.status_code == 200
    return response.json()["data"]["user"]["id"]
