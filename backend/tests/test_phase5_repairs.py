"""Phase 5 repair endpoints fail closed until a reviewed catalog is approved."""

import uuid

from app.db.client import get_db_client
from tests.test_telemetry_sync import _link_device, _register_user


def _proposal(client, email: str):
    user_token = _register_user(client, email)
    device_id, _ = _link_device(client, user_token)
    with get_db_client().connection() as conn:
        user = conn.execute("SELECT user_id FROM devices WHERE id = ?", (device_id,)).fetchone()
        session_id = str(uuid.uuid4())
        proposal_id = str(uuid.uuid4())
        conn.execute("INSERT INTO diagnostic_sessions (id,device_id,user_id,status,trigger_source,created_at) VALUES (?,?,?,?,?,?)", (session_id, device_id, user["user_id"], "undetermined", "manual_user_request", "2026-12-04T10:00:00Z"))
        conn.execute("INSERT INTO repair_proposals (id,device_id,session_id,action_key,title,what_will_change,why_proposed,risks_and_side_effects,status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", (proposal_id, device_id, session_id, "MOCK_FIXTURE_unapproved_action", "MOCK_FIXTURE proposal", "MOCK_FIXTURE change", "MOCK_FIXTURE reason", "MOCK_FIXTURE risks", "pending_approval", "2026-12-04T10:01:00Z"))
    return user_token, proposal_id


def test_approved_decision_requires_acknowledgement_and_catalog_action(client):
    token, proposal_id = _proposal(client, "phase5-approval@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    missing_ack = client.post(f"/v1/repairs/proposals/{proposal_id}/decision", headers=headers, json={"decision": "approved", "acknowledgedRisks": False})
    assert missing_ack.status_code == 400
    unknown_action = client.post(f"/v1/repairs/proposals/{proposal_id}/decision", headers=headers, json={"decision": "approved", "acknowledgedRisks": True})
    assert unknown_action.status_code == 422
    assert unknown_action.json()["error"]["code"] == "INVALID_REPAIR_ACTION"


def test_rejection_is_audited_and_cannot_be_repeated(client):
    token, proposal_id = _proposal(client, "phase5-reject@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    rejected = client.post(f"/v1/repairs/proposals/{proposal_id}/decision", headers=headers, json={"decision": "rejected", "acknowledgedRisks": False, "note": "MOCK_FIXTURE rejection"})
    assert rejected.status_code == 200
    assert rejected.json()["data"]["approval"]["decision"] == "rejected"
    assert rejected.json()["data"]["execution"] is None
    duplicate = client.post(f"/v1/repairs/proposals/{proposal_id}/decision", headers=headers, json={"decision": "rejected", "acknowledgedRisks": False})
    assert duplicate.status_code == 409


def test_repair_proposal_ownership_is_hidden(client):
    owner_token, proposal_id = _proposal(client, "phase5-owner@example.com")
    other_token = _register_user(client, "phase5-other@example.com")
    response = client.get(f"/v1/repairs/proposals/{proposal_id}", headers={"Authorization": f"Bearer {other_token}"})
    assert response.status_code == 404
    listed = client.get("/v1/repairs/proposals?page=1&limit=10", headers={"Authorization": f"Bearer {owner_token}"})
    assert listed.status_code == 200 and listed.json()["data"][0]["id"] == proposal_id
