"""Unit tests for service/runner.py — loop, wiring, clean shutdown (P2-TST-02)."""

from __future__ import annotations

import logging
import threading
import time
import uuid

from collectors.metrics import MetricSample
from config import AgentConfig
from service.runner import (
    EVENTS_SINCE_STATE_KEY,
    AgentService,
)
from storage.local_queue import LocalQueue


def silent_logger() -> logging.Logger:
    logger = logging.getLogger("agent_service_test")
    logger.handlers = [logging.NullHandler()]
    logger.propagate = False
    return logger


def make_config(tmp_path) -> AgentConfig:
    return AgentConfig(
        api_base_url="http://agent-test/v1",
        agent_version="1.0.0",
        log_dir=tmp_path / "logs",
        log_max_bytes=10_000,
        log_backup_count=1,
        queue_db_path=tmp_path / "queue.db",
        metrics_interval_seconds=3600,
        events_interval_seconds=3600,
        software_interval_seconds=3600,
        heartbeat_interval_seconds=3600,
        sync_interval_seconds=3600,
    )


class FakeMetrics:
    def __init__(self):
        self.warmup_called = False

    def warmup(self):
        self.warmup_called = True

    def collect(self) -> MetricSample:
        return MetricSample(
            clientRecordId=str(uuid.uuid4()),
            occurredAt="2026-12-04T12:00:00.000Z",
            cpuPercent=11.0,
            ramPercent=44.0,
            ramUsedMb=1000,
            ramTotalMb=2000,
            storageUsedPercent=50.0,
            storageFreeGb=100.0,
            batteryPercent=None,
            batteryStatus="unavailable",
            temperatureC=None,
            temperatureStatus="unavailable",
        )

    def sensor_availability(self):
        return {"battery": "unavailable", "temperature": "unavailable"}


class FakeEvents:
    def __init__(self, events=None):
        self.events = events or []
        self.since_values: list[str | None] = []

    def collect(self, since: str | None = None):
        self.since_values.append(since)
        return list(self.events)


class FakeSoftware:
    def __init__(self):
        self.changes_calls = 0
        self.updates_calls = 0

    def collect_changes(self, previous, epoch, occurred_at=None):
        self.changes_calls += 1
        current = {"app": {"name": "App", "version": "1.0", "publisher": None}}
        if previous is None:
            return [], current, 0
        return [], current, epoch

    def collect_updates(self, previous_state, occurred_at=None, limit=50):
        self.updates_calls += 1
        return [], previous_state


class FakeSyncClient:
    def __init__(self):
        self.auth_revoked = False
        self.heartbeats: list[dict] = []
        self.flushes = 0

    def heartbeat(self, local_queue_size, sensor_availability):
        self.heartbeats.append(
            {"localQueueSize": local_queue_size, "sensorAvailability": dict(sensor_availability)}
        )
        return {"serverTime": "2026-12-04T12:00:01.000Z", "hasPendingTasks": False, "pendingTaskCount": 0}

    def flush(self, queue):
        from sync.client import FlushReport

        self.flushes += 1
        return FlushReport()


def make_service(tmp_path, events=None, sync=None) -> AgentService:
    return AgentService(
        config=make_config(tmp_path),
        queue=LocalQueue(tmp_path / "queue.db"),
        sync_client=sync or FakeSyncClient(),
        credential_store=object(),  # unused by fakes
        metrics_collector=FakeMetrics(),
        events_collector=FakeEvents(events),
        software_collector=FakeSoftware(),
        logger=silent_logger(),
    )


def test_run_once_collects_and_syncs(tmp_path):
    service = make_service(tmp_path)
    service.run_once()

    assert service.queue.pending_count() == 1  # one metric sample buffered
    assert len(service.sync_client.heartbeats) == 1
    assert service.sync_client.heartbeats[0]["localQueueSize"] == 1
    assert service.sync_client.heartbeats[0]["sensorAvailability"] == {
        "battery": "unavailable",
        "temperature": "unavailable",
    }
    assert service.sync_client.flushes == 1
    assert service.software.changes_calls == 1
    assert service.software.updates_calls == 1
    service.queue.close()


def test_event_cursor_persisted_after_queueing(tmp_path):
    from collectors.events import SystemEvent

    event = SystemEvent(
        clientRecordId=str(uuid.uuid4()),
        occurredAt="2026-12-04T12:03:00.000Z",
        logSource="System",
        eventCode="41",
        severity="critical",
        providerName=None,
        summary="x",
    )
    service = make_service(tmp_path, events=[event])
    service.collect_events()

    assert service.queue.pending_count() == 1
    assert service.queue.state_get(EVENTS_SINCE_STATE_KEY) == "2026-12-04T12:03:00.000Z"

    # Second call passes the cursor forward (dedup-safe via deterministic ids).
    service.events.since_values = []
    service.collect_events()
    assert service.events.since_values[-1] == "2026-12-04T12:03:00.000Z"
    assert service.queue.pending_count() == 1  # same clientRecordId ignored locally
    service.queue.close()


def test_heartbeat_skipped_after_auth_revoked(tmp_path):
    sync = FakeSyncClient()
    sync.auth_revoked = True
    service = make_service(tmp_path, sync=sync)
    service.send_heartbeat()
    service.flush_queue()

    assert sync.heartbeats == []
    assert sync.flushes == 0
    service.queue.close()


def test_heartbeat_failure_never_kills_the_loop(tmp_path):
    class ExplodingSync(FakeSyncClient):
        def heartbeat(self, local_queue_size, sensor_availability):
            raise RuntimeError("backend unreachable")

    sync = ExplodingSync()
    service = make_service(tmp_path, sync=sync)
    service.send_heartbeat()  # must not raise
    service.flush_queue()
    service.queue.close()


def test_clean_start_and_shutdown(tmp_path):
    service = make_service(tmp_path)
    service.metrics.warmup()

    thread = threading.Thread(target=service.run, name="agent-service-test", daemon=True)
    thread.start()
    time.sleep(0.3)
    service.stop()
    thread.join(timeout=10)

    assert not thread.is_alive()  # clean shutdown, no hang
    service.queue.close()


def test_collector_failure_is_logged_not_fatal(tmp_path):
    class BrokenMetrics(FakeMetrics):
        def collect(self):
            raise RuntimeError("sensor exploded")

    service = make_service(tmp_path)
    service.metrics = BrokenMetrics()

    service._safe("metrics", service.collect_metrics)  # must not raise
    assert service.queue.pending_count() == 0
    service.queue.close()
