"""Integration tests for /v1/agent/heartbeat and /v1/agent/sync/batch (P2-TST-01)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.db.client import get_db_client

AGENT_PATH = "/v1/agent"


def _register_user(client: TestClient, email: str) -> str:
    res = client.post("/v1/auth/register", json={"email": email, "password": "Password123!"})
    assert res.status_code == 201
    return res.json()["data"]["accessToken"]


def _link_device(client: TestClient, user_token: str) -> tuple[str, str]:
    """Register + link a Windows 11 device; returns (deviceId, deviceToken)."""
    headers = {"Authorization": f"Bearer {user_token}"}
    req = client.post(
        "/v1/devices/link-requests", headers=headers, json={"userConsentConfirmed": True}
    )
    assert req.status_code == 201
    linking_code = req.json()["data"]["linkingCode"]

    res = client.post(
        f"{AGENT_PATH}/link/complete",
        json={
            "linkingCode": linking_code,
            "explicitConsentAccepted": True,
            "deviceInfo": {
                "deviceName": "DESKTOP-HOME",
                "osName": "Windows 11",
                "osVersion": "24H2",
                "architecture": "x64",
                "agentVersion": "1.0.0",
            },
        },
    )
    assert res.status_code == 201
    data = res.json()["data"]
    return data["deviceId"], data["deviceToken"]


def _agent_headers(device_id: str, device_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {device_token}", "X-Device-Id": device_id}


def _metric(client_record_id: str | None = None, occurred_at: str = "2026-12-04T11:45:00.000Z") -> dict:
    return {
        "clientRecordId": client_record_id or str(uuid.uuid4()),
        "occurredAt": occurred_at,
        "cpuPercent": 42.5,
        "ramPercent": 68.0,
        "ramUsedMb": 11141,
        "ramTotalMb": 16384,
        "storageUsedPercent": 71.2,
        "storageFreeGb": 142.5,
        "batteryPercent": None,
        "batteryStatus": "unavailable",
        "temperatureC": None,
        "temperatureStatus": "unavailable",
    }


def _system_event(client_record_id: str | None = None) -> dict:
    return {
        "clientRecordId": client_record_id or str(uuid.uuid4()),
        "occurredAt": "2026-12-04T11:46:12.000Z",
        "logSource": "System",
        "eventCode": "41",
        "severity": "critical",
        "providerName": "Microsoft-Windows-Kernel-Power",
        "summary": "The system has rebooted without cleanly shutting down first.",
    }


def _software_change() -> dict:
    return {
        "clientRecordId": str(uuid.uuid4()),
        "occurredAt": "2026-12-04T11:47:00.000Z",
        "action": "installed",
        "softwareName": "Example Editor",
        "version": "3.2.1",
        "publisher": "Example Corp",
    }


def _software_update() -> dict:
    return {
        "clientRecordId": str(uuid.uuid4()),
        "occurredAt": "2026-12-04T11:48:00.000Z",
        "updateType": "os",
        "title": "2026-12 Cumulative Update (MOCK_FIXTURE)",
        "version": None,
        "status": "pending",
    }


def _count(table: str, device_id: str) -> int:
    db = get_db_client()
    with db.connection() as conn:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM {table} WHERE device_id = ?", (device_id,)
        ).fetchone()
    return int(row["n"])


# --------------------------------------------------------------------- heartbeat
def test_heartbeat_valid_agent_returns_200_and_updates_device(client: TestClient) -> None:
    token = _register_user(client, "hb-owner@example.com")
    device_id, device_token = _link_device(client, token)

    res = client.post(
        f"{AGENT_PATH}/heartbeat",
        headers=_agent_headers(device_id, device_token),
        json={
            "agentVersion": "1.0.0",
            "localQueueSize": 3,
            "sensorAvailability": {"battery": "unavailable", "temperature": "unavailable"},
            "timestamp": "2026-12-04T12:00:00.000Z",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["hasPendingTasks"] is False  # Phase 2: task queue is Phase 4/5
    assert body["data"]["pendingTaskCount"] == 0
    assert body["data"]["serverTime"].endswith("Z")

    db = get_db_client()
    with db.connection() as conn:
        device = conn.execute(
            "SELECT last_seen_at, agent_version FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
    assert device["last_seen_at"] is not None
    assert device["agent_version"] == "1.0.0"


def test_heartbeat_missing_device_header_returns_401(client: TestClient) -> None:
    token = _register_user(client, "hb-nohdr@example.com")
    _device_id, device_token = _link_device(client, token)

    res = client.post(
        f"{AGENT_PATH}/heartbeat",
        headers={"Authorization": f"Bearer {device_token}"},
        json={
            "agentVersion": "1.0.0",
            "localQueueSize": 0,
            "sensorAvailability": {"battery": "available", "temperature": "unavailable"},
            "timestamp": "2026-12-04T12:00:00.000Z",
        },
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "AUTH_REQUIRED"


def test_heartbeat_revoked_token_returns_401_token_invalid(client: TestClient) -> None:
    token = _register_user(client, "hb-revoked@example.com")
    device_id, device_token = _link_device(client, token)

    revoke = client.post(
        "/v1/devices/current/credentials/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert revoke.status_code == 200

    res = client.post(
        f"{AGENT_PATH}/heartbeat",
        headers=_agent_headers(device_id, device_token),
        json={
            "agentVersion": "1.0.0",
            "localQueueSize": 0,
            "sensorAvailability": {"battery": "unavailable", "temperature": "unavailable"},
            "timestamp": "2026-12-04T12:00:00.000Z",
        },
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_INVALID"


def test_heartbeat_invalid_payload_returns_400(client: TestClient) -> None:
    token = _register_user(client, "hb-bad@example.com")
    device_id, device_token = _link_device(client, token)

    res = client.post(
        f"{AGENT_PATH}/heartbeat",
        headers=_agent_headers(device_id, device_token),
        json={"agentVersion": "1.0.0"},  # missing required fields
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------------- sync batch
def test_sync_batch_full_payload_accepted_counts_and_occurred_at_preserved(
    client: TestClient,
) -> None:
    token = _register_user(client, "sync-owner@example.com")
    device_id, device_token = _link_device(client, token)

    batch_id = str(uuid.uuid4())
    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={
            "batchId": batch_id,
            "metricSamples": [_metric()],
            "systemEvents": [_system_event()],
            "softwareChanges": [_software_change()],
            "softwareUpdates": [_software_update()],
        },
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["batchId"] == batch_id
    assert data["acceptedCounts"] == {
        "metricSamples": 1,
        "systemEvents": 1,
        "softwareChanges": 1,
        "softwareUpdates": 1,
    }
    assert data["duplicateSkippedCount"] == 0
    assert data["syncedAt"].endswith("Z")

    # Rows landed in the right tables.
    assert _count("metric_samples", device_id) == 1
    assert _count("system_events", device_id) == 1
    assert _count("installed_software", device_id) == 1
    assert _count("software_updates", device_id) == 1

    # Original occurred_at preserved separately from server synced_at (FR-10).
    db = get_db_client()
    with db.connection() as conn:
        row = conn.execute(
            "SELECT occurred_at, synced_at FROM metric_samples WHERE device_id = ?",
            (device_id,),
        ).fetchone()
    assert row["occurred_at"] == "2026-12-04T11:45:00.000Z"
    assert row["synced_at"] != row["occurred_at"]  # server time kept separate

    # devices.last_sync_at updated.
    with db.connection() as conn:
        device = conn.execute(
            "SELECT last_sync_at FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
    assert device["last_sync_at"] is not None


def test_sync_batch_duplicate_batch_id_is_idempotent(client: TestClient) -> None:
    token = _register_user(client, "sync-dup@example.com")
    device_id, device_token = _link_device(client, token)

    batch_id = str(uuid.uuid4())
    metric = _metric()
    payload = {
        "batchId": batch_id,
        "metricSamples": [metric],
        "systemEvents": [_system_event()],
        "softwareChanges": [],
        "softwareUpdates": [],
    }

    first = client.post(
        f"{AGENT_PATH}/sync/batch", headers=_agent_headers(device_id, device_token), json=payload
    )
    assert first.status_code == 200
    assert first.json()["data"]["acceptedCounts"]["metricSamples"] == 1

    # Same batchId retried (network retry) -> everything skipped, 0 extra rows.
    second = client.post(
        f"{AGENT_PATH}/sync/batch", headers=_agent_headers(device_id, device_token), json=payload
    )
    assert second.status_code == 200
    data = second.json()["data"]
    assert data["acceptedCounts"] == {
        "metricSamples": 0,
        "systemEvents": 0,
        "softwareChanges": 0,
        "softwareUpdates": 0,
    }
    assert data["duplicateSkippedCount"] == 2

    assert _count("metric_samples", device_id) == 1
    assert _count("system_events", device_id) == 1

    db = get_db_client()
    with db.connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM sync_queue WHERE device_id = ? AND batch_id = ?",
            (device_id, batch_id),
        ).fetchone()
    assert int(row["n"]) == 1  # one sync_queue row per batchId


def test_sync_batch_duplicate_client_record_id_across_batches(client: TestClient) -> None:
    token = _register_user(client, "sync-duprec@example.com")
    device_id, device_token = _link_device(client, token)

    shared_record_id = str(uuid.uuid4())
    headers = _agent_headers(device_id, device_token)

    res1 = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=headers,
        json={
            "batchId": str(uuid.uuid4()),
            "metricSamples": [_metric(client_record_id=shared_record_id)],
        },
    )
    assert res1.status_code == 200
    assert res1.json()["data"]["acceptedCounts"]["metricSamples"] == 1

    # Different batchId but same (device_id, client_record_id) -> skipped.
    res2 = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=headers,
        json={
            "batchId": str(uuid.uuid4()),
            "metricSamples": [_metric(client_record_id=shared_record_id)],
        },
    )
    assert res2.status_code == 200
    assert res2.json()["data"]["acceptedCounts"]["metricSamples"] == 0
    assert res2.json()["data"]["duplicateSkippedCount"] == 1
    assert _count("metric_samples", device_id) == 1


def test_sync_batch_rejects_bad_timestamp(client: TestClient) -> None:
    token = _register_user(client, "sync-badts@example.com")
    device_id, device_token = _link_device(client, token)

    bad = _metric()
    bad["occurredAt"] = "not-a-timestamp"
    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4()), "metricSamples": [bad]},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_sync_batch_rejects_timestamp_without_timezone(client: TestClient) -> None:
    token = _register_user(client, "sync-naive-ts@example.com")
    device_id, device_token = _link_device(client, token)
    sample = _metric()
    sample["occurredAt"] = "2026-12-04T11:45:00"

    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4()), "metricSamples": [sample]},
    )

    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_sync_batch_rejects_sensor_honesty_violation(client: TestClient) -> None:
    token = _register_user(client, "sync-honesty@example.com")
    device_id, device_token = _link_device(client, token)

    dishonest = _metric()
    dishonest["batteryPercent"] = 55.0  # value present while status unavailable
    dishonest["batteryStatus"] = "unavailable"

    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4()), "metricSamples": [dishonest]},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    # null + unavailable remains valid.
    honest = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4()), "metricSamples": [_metric()]},
    )
    assert honest.status_code == 200


def test_sync_batch_revoked_token_returns_401_token_invalid(client: TestClient) -> None:
    token = _register_user(client, "sync-revoked@example.com")
    device_id, device_token = _link_device(client, token)

    client.post(
        "/v1/devices/current/credentials/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )

    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4()), "metricSamples": [_metric()]},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_INVALID"
    assert _count("metric_samples", device_id) == 0


def test_sync_batch_empty_batch_is_accepted(client: TestClient) -> None:
    token = _register_user(client, "sync-empty@example.com")
    device_id, device_token = _link_device(client, token)

    res = client.post(
        f"{AGENT_PATH}/sync/batch",
        headers=_agent_headers(device_id, device_token),
        json={"batchId": str(uuid.uuid4())},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["acceptedCounts"] == {
        "metricSamples": 0,
        "systemEvents": 0,
        "softwareChanges": 0,
        "softwareUpdates": 0,
    }
