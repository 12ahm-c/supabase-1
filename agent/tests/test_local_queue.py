"""Unit tests for storage/local_queue.py — offline buffering (P2-TST-02)."""

from __future__ import annotations

import uuid

from storage.local_queue import LocalQueue


def _metric(record_id: str, occurred_at: str, cpu: float = 10.0) -> dict:
    return {
        "clientRecordId": record_id,
        "occurredAt": occurred_at,
        "cpuPercent": cpu,
        "ramPercent": 50.0,
        "ramUsedMb": 100,
        "ramTotalMb": 200,
        "storageUsedPercent": 40.0,
        "storageFreeGb": 100.0,
        "batteryPercent": None,
        "batteryStatus": "unavailable",
        "temperatureC": None,
        "temperatureStatus": "unavailable",
    }


def test_enqueue_and_pending_batches_fifo(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")

    batch_a = queue.enqueue("metric_sample", [_metric(str(uuid.uuid4()), "2026-12-04T12:00:00.000Z")])
    batch_b = queue.enqueue("system_event", [
        {
            "clientRecordId": str(uuid.uuid4()),
            "occurredAt": "2026-12-04T12:01:00.000Z",
            "logSource": "System",
            "eventCode": "41",
            "severity": "critical",
            "providerName": None,
            "summary": "x",
        }
    ])

    # FIFO: first queued batch is first out.
    assert queue.pending_batch_ids() == [batch_a, batch_b]
    assert queue.pending_count() == 2

    first = queue.get_batch(batch_a)
    assert len(first) == 1
    assert first[0].occurred_at == "2026-12-04T12:00:00.000Z"
    queue.close()


def test_records_survive_restart_with_order(tmp_path):
    db = tmp_path / "queue.db"
    ids = [str(uuid.uuid4()) for _ in range(3)]
    occurred = [
        "2026-12-04T12:00:00.000Z",
        "2026-12-04T12:01:00.000Z",
        "2026-12-04T12:02:00.000Z",
    ]

    queue = LocalQueue(db)
    batch = queue.enqueue(
        "metric_sample",
        [_metric(rid, at) for rid, at in zip(ids, occurred)],
    )
    queue.close()

    # Simulate a Windows restart: reopen the same file.
    reopened = LocalQueue(db)
    assert reopened.pending_count() == 3
    records = reopened.get_batch(batch)
    assert [r.client_record_id for r in records] == ids  # insertion order kept
    assert [r.occurred_at for r in records] == occurred  # original occurredAt kept
    reopened.close()


def test_duplicate_client_record_id_is_ignored_locally(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")
    record_id = str(uuid.uuid4())

    queue.enqueue("metric_sample", [_metric(record_id, "2026-12-04T12:00:00.000Z")])
    queue.enqueue("metric_sample", [_metric(record_id, "2026-12-04T12:05:00.000Z")])

    assert queue.pending_count() == 1  # no local duplication
    queue.close()


def test_confirm_batch_purges_only_after_server_confirmation(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")
    batch = queue.enqueue("metric_sample", [_metric(str(uuid.uuid4()), "2026-12-04T12:00:00.000Z")])

    # Nothing is deleted while the server has not confirmed.
    assert queue.pending_count() == 1
    assert queue.get_batch(batch)

    removed = queue.confirm_batch(batch)
    assert removed == 1
    assert queue.pending_count() == 0
    assert queue.pending_batch_ids() == []
    queue.close()


def test_confirm_batch_leaves_other_batches_intact(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")
    batch_a = queue.enqueue("metric_sample", [_metric(str(uuid.uuid4()), "2026-12-04T12:00:00.000Z")])
    queue.enqueue("metric_sample", [_metric(str(uuid.uuid4()), "2026-12-04T12:01:00.000Z")])

    queue.confirm_batch(batch_a)
    assert queue.pending_count() == 1
    queue.close()


def test_state_key_value_store(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")
    assert queue.state_get("events.since") is None

    queue.state_set("events.since", "2026-12-04T12:00:00.000Z")
    queue.state_set("events.since", "2026-12-04T12:10:00.000Z")  # upsert
    assert queue.state_get("events.since") == "2026-12-04T12:10:00.000Z"
    queue.close()


def test_rejects_unknown_kind_and_incomplete_records(tmp_path):
    queue = LocalQueue(tmp_path / "queue.db")
    try:
        queue.enqueue("not_a_kind", [])
        raise AssertionError("expected ValueError for unknown kind")
    except ValueError:
        pass

    try:
        queue.enqueue("metric_sample", [{"cpuPercent": 1.0}])
        raise AssertionError("expected ValueError for missing ids")
    except ValueError:
        pass
    queue.close()


def test_queue_inside_default_user_data_directory():
    from storage.local_queue import default_queue_path

    path = default_queue_path()
    assert path.name == "queue.db"
    assert "SmartPCTechnician" in str(path)
