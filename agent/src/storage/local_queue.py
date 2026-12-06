"""Offline SQLite local queue preserving original occurredAt (Phase 2 — P2-AG-05).

Buffers ``metricSamples``, ``systemEvents``, ``softwareChanges`` and
``softwareUpdates`` inside the user data directory
(``%LOCALAPPDATA%\\SmartPCTechnician\\queue.db``) while the internet or the
Backend is unreachable, and guarantees:

- FIFO / chronological delivery order across outages and Windows restarts
  (monotonic row ids, batches created in collection order) — `FR-10`.
- Records are purged **only** after the server confirms the batch.
- Local deduplication on ``(kind, client_record_id)`` so a crash between
  queueing and state persistence can never create duplicates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Sequence
import uuid

QUEUE_KINDS = ("metric_sample", "system_event", "software_change", "software_update")

KIND_TO_PAYLOAD_KEY: dict[str, str] = {
    "metric_sample": "metricSamples",
    "system_event": "systemEvents",
    "software_change": "softwareChanges",
    "software_update": "softwareUpdates",
}


def default_queue_path() -> Path:
    """Default queue location inside the user-scoped app data directory."""
    from config import default_data_dir  # deferred to avoid import cycles

    return default_data_dir() / "queue.db"


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class QueueRecord:
    """One buffered record awaiting server confirmation."""

    id: int
    kind: str
    batch_id: str
    client_record_id: str
    occurred_at: str
    payload: dict[str, Any]
    status: str


class LocalQueue:
    """SQLite-backed offline queue (single process, user privileges only)."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        path = Path(db_path) if db_path is not None else default_queue_path()
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    @property
    def path(self) -> Path:
        return self._path

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS queue_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL CHECK (
                    kind IN ('metric_sample', 'system_event', 'software_change', 'software_update')
                ),
                batch_id TEXT NOT NULL,
                client_record_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'synced')),
                created_at TEXT NOT NULL,
                UNIQUE (kind, client_record_id)
            );
            CREATE INDEX IF NOT EXISTS idx_queue_items_pending
                ON queue_items (status, id);
            CREATE TABLE IF NOT EXISTS queue_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS diagnostic_task_results (
                task_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS repair_task_results (
                execution_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS repair_execution_claims (
                execution_id TEXT PRIMARY KEY,
                claimed_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def enqueue(self, kind: str, records: Sequence[dict[str, Any]]) -> str:
        """Buffer records as a new batch; returns the batch id (idempotency key).

        Records missing ``clientRecordId``/``occurredAt`` are rejected, and
        duplicates of an already-queued ``(kind, clientRecordId)`` are ignored.
        """
        if kind not in QUEUE_KINDS:
            raise ValueError(f"unknown queue kind: {kind}")
        batch_id = str(uuid.uuid4())
        created_at = _utc_now_iso()
        with self._conn:
            for record in records:
                client_record_id = record.get("clientRecordId")
                occurred_at = record.get("occurredAt")
                if not client_record_id or not occurred_at:
                    raise ValueError("record requires clientRecordId and occurredAt")
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO queue_items (
                        kind, batch_id, client_record_id, occurred_at,
                        payload, status, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'pending', ?)
                    """,
                    (
                        kind,
                        batch_id,
                        str(client_record_id),
                        str(occurred_at),
                        json.dumps(record, ensure_ascii=False),
                        created_at,
                    ),
                )
        return batch_id

    def pending_batch_ids(self) -> list[str]:
        """Batch ids in first-item (chronological) order — FIFO delivery."""
        rows = self._conn.execute(
            """
            SELECT batch_id, MIN(id) AS first_id
            FROM queue_items
            WHERE status = 'pending'
            GROUP BY batch_id
            ORDER BY first_id ASC
            """
        ).fetchall()
        return [str(row["batch_id"]) for row in rows]

    def get_batch(self, batch_id: str) -> list[QueueRecord]:
        """Return one batch ordered by insertion (collection) order."""
        rows = self._conn.execute(
            """
            SELECT id, kind, batch_id, client_record_id, occurred_at, payload, status
            FROM queue_items
            WHERE batch_id = ? AND status = 'pending'
            ORDER BY id ASC
            """,
            (batch_id,),
        ).fetchall()
        return [
            QueueRecord(
                id=int(row["id"]),
                kind=str(row["kind"]),
                batch_id=str(row["batch_id"]),
                client_record_id=str(row["client_record_id"]),
                occurred_at=str(row["occurred_at"]),
                payload=json.loads(row["payload"]),
                status=str(row["status"]),
            )
            for row in rows
        ]

    def confirm_batch(self, batch_id: str) -> int:
        """Purge a batch **only** after the server confirmed it. Returns rows."""
        with self._conn:
            cursor = self._conn.execute(
                """
                DELETE FROM queue_items
                WHERE batch_id = ? AND status = 'pending'
                """,
                (batch_id,),
            )
        return cursor.rowcount

    def pending_count(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM queue_items WHERE status = 'pending'"
        ).fetchone()
        return int(row["n"])

    def pending_record_ids(self) -> list[str]:
        """All queued client record ids (for duplicate/loss assertions)."""
        rows = self._conn.execute(
            """
            SELECT kind || ':' || client_record_id AS rid
            FROM queue_items
            ORDER BY id ASC
            """
        ).fetchall()
        return [str(row["rid"]) for row in rows]

    def state_get(self, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM queue_state WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row is not None else None

    def state_set(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO queue_state (key, value) VALUES (?, ?)
                ON CONFLICT (key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def save_diagnostic_result(self, task_id: str, payload: dict[str, Any]) -> None:
        """Persist one Agent task result until the server acknowledges it."""
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO diagnostic_task_results (task_id, payload, created_at) VALUES (?, ?, ?)",
                (task_id, json.dumps(payload, ensure_ascii=False), _utc_now_iso()),
            )

    def pending_diagnostic_results(self) -> list[tuple[str, dict[str, Any]]]:
        rows = self._conn.execute("SELECT task_id, payload FROM diagnostic_task_results ORDER BY created_at, task_id").fetchall()
        return [(str(row["task_id"]), json.loads(row["payload"])) for row in rows]

    def confirm_diagnostic_result(self, task_id: str) -> bool:
        with self._conn:
            cursor = self._conn.execute("DELETE FROM diagnostic_task_results WHERE task_id = ?", (task_id,))
        return cursor.rowcount > 0

    def save_repair_result(self, execution_id: str, payload: dict[str, Any]) -> None:
        """Persist an execution result until the server acknowledges it."""
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO repair_task_results (execution_id, payload, created_at) VALUES (?, ?, ?)",
                (execution_id, json.dumps(payload, ensure_ascii=False), _utc_now_iso()),
            )

    def pending_repair_results(self) -> list[tuple[str, dict[str, Any]]]:
        rows = self._conn.execute(
            "SELECT execution_id, payload FROM repair_task_results ORDER BY created_at, execution_id"
        ).fetchall()
        return [(str(row["execution_id"]), json.loads(row["payload"])) for row in rows]

    def confirm_repair_result(self, execution_id: str) -> bool:
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM repair_task_results WHERE execution_id = ?", (execution_id,)
            )
        return cursor.rowcount > 0

    def claim_repair_execution(self, execution_id: str) -> bool:
        """Durably claim an execution once, before invoking its action."""
        with self._conn:
            cursor = self._conn.execute(
                "INSERT OR IGNORE INTO repair_execution_claims (execution_id, claimed_at) VALUES (?, ?)",
                (execution_id, _utc_now_iso()),
            )
        return cursor.rowcount == 1

    def close(self) -> None:
        self._conn.close()
