"""Phase 3 authenticated read-model, notification, and privacy API tests."""
import uuid
from app.db.client import get_db_client
from tests.test_telemetry_sync import _agent_headers, _link_device, _metric, _register_user


def _linked(client, email: str):
    user_token = _register_user(client, email)
    device_id, device_token = _link_device(client, user_token)
    return user_token, device_id, device_token


def test_dashboard_and_metric_read_models_use_ingested_data(client):
    user_token, device_id, device_token = _linked(client, "phase3-metrics@example.com")
    sample = _metric(occurred_at="2026-12-04T11:45:00.000Z")
    ingest = client.post("/v1/agent/sync/batch", headers=_agent_headers(device_id, device_token), json={"batchId": str(uuid.uuid4()), "metricSamples": [sample]})
    assert ingest.status_code == 200

    headers = {"Authorization": f"Bearer {user_token}"}
    dashboard = client.get("/v1/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["data"]["hasLinkedDevice"] is True
    assert dashboard.json()["data"]["latestMetrics"]["batteryPercent"] is None
    latest = client.get("/v1/metrics/latest", headers=headers)
    assert latest.json()["data"]["occurredAt"] == sample["occurredAt"]
    history = client.get("/v1/metrics/history?page=1&limit=10", headers=headers)
    assert history.json()["meta"] == {"page": 1, "limit": 10, "total": 1}


def test_reports_notifications_and_read_state_are_owner_scoped(client):
    user_token, device_id, _ = _linked(client, "phase3-alerts@example.com")
    db = get_db_client()
    notification_id = str(uuid.uuid4())
    with db.connection() as conn:
        conn.execute("INSERT INTO notifications (id,user_id,device_id,severity,title,body,reason,source,dedup_key,is_read,read_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (notification_id, _user_id_from_token(client, user_token), device_id, "critical", "Fixture", "Fixture body", "Fixture reason", "MOCK_FIXTURE", f"test:{notification_id}", db.bool_val(False), None, "2026-12-04T12:00:00.000Z"))
    headers = {"Authorization": f"Bearer {user_token}"}
    listed = client.get("/v1/notifications?unreadOnly=true", headers=headers)
    assert listed.json()["meta"]["unreadCount"] == 1
    assert client.patch(f"/v1/notifications/{notification_id}/read", headers=headers).json()["data"]["isRead"] is True


def _user_id_from_token(client, token: str) -> str:
    response = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    return response.json()["data"]["user"]["id"]


def test_privacy_deletion_requires_confirmation_and_removes_device_telemetry(client):
    user_token, device_id, device_token = _linked(client, "phase3-privacy@example.com")
    client.post("/v1/agent/sync/batch", headers=_agent_headers(device_id, device_token), json={"batchId": str(uuid.uuid4()), "metricSamples": [_metric()]})
    headers = {"Authorization": f"Bearer {user_token}"}
    rejected = client.request("DELETE", "/v1/privacy/device-data", headers=headers, json={"confirmDeletion": False})
    assert rejected.status_code == 400
    deleted = client.request("DELETE", "/v1/privacy/device-data", headers=headers, json={"confirmDeletion": True})
    assert deleted.status_code == 200 and deleted.json()["data"]["deleted"] is True
    with get_db_client().connection() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM metric_samples WHERE device_id = ?", (device_id,)).fetchone()["n"] == 0
