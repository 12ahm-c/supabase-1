"""Unit tests for sync/client.py — auth, retry, offline outage (P2-TST-02/03)."""

from __future__ import annotations

import uuid

import httpx
import pytest

from config import AgentConfig
from storage.local_queue import LocalQueue
from sync.client import (
    FlushReport,
    SyncAuthError,
    SyncClient,
    SyncRejectedError,
    SyncTransientError,
    group_records,
)

DEVICE_ID = "11111111-1111-4111-8111-111111111111"
CREDENTIAL_ID = "22222222-2222-4222-8222-222222222222"
DEVICE_TOKEN = "dev_tok_test_token_value"


class FakeCredentialStore:
    def __init__(self, creds=None):
        self._creds = creds

    def load(self):
        return self._creds

    def save(self, creds):
        self._creds = creds


def make_creds():
    from storage.credentials import StoredDeviceCredentials

    return StoredDeviceCredentials(
        device_id=DEVICE_ID,
        credential_id=CREDENTIAL_ID,
        device_token=DEVICE_TOKEN,
        token_expires_at="2027-01-04T12:00:00.000Z",
    )


def make_config(tmp_path) -> AgentConfig:
    return AgentConfig(
        api_base_url="http://agent-test/v1",
        agent_version="1.0.0",
        log_dir=tmp_path / "logs",
        log_max_bytes=10_000,
        log_backup_count=1,
        queue_db_path=tmp_path / "queue.db",
        sync_max_backoff_seconds=300,
    )


def make_client(tmp_path, transport, store=None) -> SyncClient:
    return SyncClient(
        config=make_config(tmp_path),
        credential_store=store or FakeCredentialStore(make_creds()),
        transport=transport,
        logger=_silent_logger(),
    )


def _silent_logger():
    import logging

    logger = logging.getLogger("sync_client_test")
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


def ok_envelope(data):
    return httpx.Response(200, json={"success": True, "data": data, "error": None, "meta": None})


def test_heartbeat_payload_and_headers(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["authorization"] = request.headers.get("authorization")
        seen["device_id"] = request.headers.get("x-device-id")
        seen["body"] = json_loads(request)
        return ok_envelope(
            {
                "serverTime": "2026-12-04T12:00:01.000Z",
                "hasPendingTasks": False,
                "pendingTaskCount": 0,
            }
        )

    client = make_client(tmp_path, httpx.MockTransport(handler))
    data = client.heartbeat(
        local_queue_size=3,
        sensor_availability={"battery": "unavailable", "temperature": "unavailable"},
    )

    assert seen["path"] == "/v1/agent/heartbeat"
    assert seen["authorization"] == f"Bearer {DEVICE_TOKEN}"
    assert seen["device_id"] == DEVICE_ID

    body = seen["body"]
    assert body["agentVersion"] == "1.0.0"
    assert body["localQueueSize"] == 3
    assert body["sensorAvailability"] == {"battery": "unavailable", "temperature": "unavailable"}
    assert body["timestamp"].endswith("Z")

    assert data["hasPendingTasks"] is False
    assert data["pendingTaskCount"] == 0


def test_sync_batch_posts_contract_payload(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json_loads(request)
        return ok_envelope(
            {
                "batchId": seen["body"]["batchId"],
                "syncedAt": "2026-12-04T12:00:05.000Z",
                "acceptedCounts": {
                    "metricSamples": 1,
                    "systemEvents": 0,
                    "softwareChanges": 0,
                    "softwareUpdates": 0,
                },
                "duplicateSkippedCount": 0,
            }
        )

    queue = LocalQueue(tmp_path / "queue.db")
    record_id = str(uuid.uuid4())
    batch_id = queue.enqueue(
        "metric_sample",
        [
            {
                "clientRecordId": record_id,
                "occurredAt": "2026-12-04T11:45:00.000Z",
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
        ],
    )
    records = queue.get_batch(batch_id)

    client = make_client(tmp_path, httpx.MockTransport(handler))
    client.sync_batch(batch_id, group_records(records, batch_id))

    body = seen["body"]
    assert seen["path"] == "/v1/agent/sync/batch"
    assert body["batchId"] == batch_id
    assert len(body["metricSamples"]) == 1
    assert body["metricSamples"][0]["occurredAt"] == "2026-12-04T11:45:00.000Z"
    assert body["metricSamples"][0]["batteryStatus"] == "unavailable"
    assert body["systemEvents"] == [] and body["softwareUpdates"] == []
    queue.close()


def test_network_error_raises_transient_and_keeps_records(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network is down", request=request)

    queue = LocalQueue(tmp_path / "queue.db")
    queue.enqueue("metric_sample", [_sample()])

    client = make_client(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(SyncTransientError):
        client.heartbeat(0, {"battery": "unavailable", "temperature": "unavailable"})

    report = client.flush(queue)
    assert report.stopped_reason == "transient_error"
    assert report.backoff_seconds > 0
    assert queue.pending_count() == 1  # nothing lost, nothing confirmed
    queue.close()


def test_401_token_invalid_stops_syncing_cleanly(tmp_path):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(
            401,
            json={
                "success": False,
                "data": None,
                "error": {"code": "TOKEN_INVALID", "message": "تم إبطال الاعتماد."},
                "meta": None,
            },
        )

    queue = LocalQueue(tmp_path / "queue.db")
    queue.enqueue("metric_sample", [_sample()])

    client = make_client(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(SyncAuthError) as exc_info:
        client.heartbeat(1, {"battery": "unavailable", "temperature": "unavailable"})
    assert exc_info.value.code == "TOKEN_INVALID"
    assert client.auth_revoked is True

    # Further flushes stop immediately without extra requests or data loss.
    report = client.flush(queue)
    assert report == FlushReport(stopped_reason="auth_revoked")
    assert len(calls) == 1
    assert queue.pending_count() == 1
    queue.close()


def test_missing_credentials_are_auth_error(tmp_path):
    client = make_client(
        tmp_path, httpx.MockTransport(lambda request: ok_envelope({})), store=FakeCredentialStore(None)
    )
    with pytest.raises(SyncAuthError) as exc_info:
        client.heartbeat(0, {"battery": "unavailable", "temperature": "unavailable"})
    assert exc_info.value.code == "NOT_LINKED"


def test_rejected_payload_keeps_records(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "success": False,
                "data": None,
                "error": {"code": "VALIDATION_ERROR", "message": "bad payload"},
                "meta": None,
            },
        )

    queue = LocalQueue(tmp_path / "queue.db")
    queue.enqueue("metric_sample", [_sample()])

    client = make_client(tmp_path, httpx.MockTransport(handler))
    report = client.flush(queue)
    assert report.stopped_reason == "rejected"
    assert queue.pending_count() == 1  # never purge on rejection
    queue.close()


def test_server_error_is_transient(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={"success": False, "data": None, "error": {"code": "INTERNAL", "message": "x"}, "meta": None},
        )

    client = make_client(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(SyncTransientError):
        client.sync_batch(str(uuid.uuid4()), group_records([], str(uuid.uuid4())))


def test_offline_outage_then_recovery_zero_loss_zero_duplicates(tmp_path):
    """P2-TST-03 automated core: queue while offline, sync on reconnect."""
    queue = LocalQueue(tmp_path / "queue.db")
    received_ids: list[str] = []
    received_batches: list[str] = []
    received_occurred: list[str] = []

    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("cable unplugged", request=request)

    offline_client = make_client(tmp_path, httpx.MockTransport(offline_handler))

    # 1. Agent keeps monitoring while the internet is down.
    for index in range(3):
        queue.enqueue("metric_sample", [_sample(cpu=10.0 + index, occurred=f"2026-12-04T12:0{index}:00.000Z")])
    report = offline_client.flush(queue)
    assert report.stopped_reason == "transient_error"
    assert queue.pending_count() == 3

    # 2. Queue (and its original occurredAt values) survive a restart.
    queue.close()
    queue = LocalQueue(tmp_path / "queue.db")
    assert queue.pending_count() == 3

    # 3. Internet is back: server records every clientRecordId exactly once.
    def online_handler(request: httpx.Request) -> httpx.Response:
        body = json_loads(request)
        received_batches.append(body["batchId"])
        for sample in body["metricSamples"]:
            received_ids.append(sample["clientRecordId"])
            received_occurred.append(sample["occurredAt"])
        return ok_envelope(
            {
                "batchId": body["batchId"],
                "syncedAt": "2026-12-04T12:10:00.000Z",
                "acceptedCounts": {
                    "metricSamples": len(body["metricSamples"]),
                    "systemEvents": 0,
                    "softwareChanges": 0,
                    "softwareUpdates": 0,
                },
                "duplicateSkippedCount": 0,
            }
        )

    online_client = make_client(tmp_path, httpx.MockTransport(online_handler))
    report = online_client.flush(queue)

    # 0% loss, 0% duplicates, original occurredAt preserved, FIFO order.
    assert report.sent_batches == 3
    assert report.synced_records == 3
    assert queue.pending_count() == 0
    assert len(received_ids) == 3
    assert len(set(received_ids)) == 3
    assert received_occurred == [
        "2026-12-04T12:00:00.000Z",
        "2026-12-04T12:01:00.000Z",
        "2026-12-04T12:02:00.000Z",
    ]

    # 4. A second flush sends nothing (everything already confirmed).
    report_again = online_client.flush(queue)
    assert report_again.sent_batches == 0
    assert report_again.synced_records == 0
    queue.close()


def test_flush_sends_multiple_kinds_grouped(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json_loads(request)
        assert set(body) == {
            "batchId",
            "metricSamples",
            "systemEvents",
            "softwareChanges",
            "softwareUpdates",
        }
        return ok_envelope(
            {
                "batchId": body["batchId"],
                "syncedAt": "2026-12-04T12:00:05.000Z",
                "acceptedCounts": {
                    "metricSamples": len(body["metricSamples"]),
                    "systemEvents": len(body["systemEvents"]),
                    "softwareChanges": len(body["softwareChanges"]),
                    "softwareUpdates": len(body["softwareUpdates"]),
                },
                "duplicateSkippedCount": 0,
            }
        )

    queue = LocalQueue(tmp_path / "queue.db")
    queue.enqueue("metric_sample", [_sample()])
    queue.enqueue(
        "system_event",
        [
            {
                "clientRecordId": str(uuid.uuid4()),
                "occurredAt": "2026-12-04T12:00:30.000Z",
                "logSource": "System",
                "eventCode": "41",
                "severity": "critical",
                "providerName": None,
                "summary": "x",
            }
        ],
    )

    client = make_client(tmp_path, httpx.MockTransport(handler))
    report = client.flush(queue)
    assert report.sent_batches == 2
    assert report.synced_records == 2
    assert queue.pending_count() == 0
    queue.close()


def test_rejected_error_message_surfaces_code():
    error = SyncRejectedError("rejected with 400 [VALIDATION_ERROR] bad")
    assert "VALIDATION_ERROR" in str(error)


def _sample(cpu: float = 42.5, occurred: str = "2026-12-04T11:45:00.000Z") -> dict:
    return {
        "clientRecordId": str(uuid.uuid4()),
        "occurredAt": occurred,
        "cpuPercent": cpu,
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


def json_loads(request: httpx.Request) -> dict:
    import json

    return json.loads(request.content.decode("utf-8"))
