"""Idempotent repository for Agent heartbeat and telemetry batch sync."""

import json
import uuid
from typing import Any

from app.core.security import to_iso_utc
from app.db.base_repository import BaseRepository


class TelemetryRepository(BaseRepository):
    """Persistence operations for metric_samples, system_events, software, and sync_queue."""

    def update_device_heartbeat(
        self,
        device_id: str,
        agent_version: str,
        last_seen_at: str,
    ) -> None:
        with self.db.connection() as conn:
            conn.execute(
                """
                UPDATE devices
                SET last_seen_at = ?, agent_version = ?, connection_state = ?
                WHERE id = ?
                """,
                (last_seen_at, agent_version, "online", device_id),
            )

    def get_existing_batch(self, device_id: str, batch_id: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM sync_queue
                WHERE device_id = ? AND batch_id = ?
                LIMIT 1
                """,
                (device_id, batch_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def persist_sync_batch(
        self,
        device_id: str,
        batch_id: str,
        synced_at: str,
        metric_samples: list[dict[str, Any]],
        system_events: list[dict[str, Any]],
        software_changes: list[dict[str, Any]],
        software_updates: list[dict[str, Any]],
    ) -> tuple[dict[str, int], int]:
        """Insert batch records idempotently preserving original occurred_at."""
        accepted = {
            "metricSamples": 0,
            "systemEvents": 0,
            "softwareChanges": 0,
            "softwareUpdates": 0,
        }
        duplicates = 0

        with self.db.connection() as conn:
            for item in metric_samples:
                cur = conn.execute(
                    """
                    INSERT INTO metric_samples (
                        id, device_id, client_record_id, occurred_at, synced_at,
                        cpu_percent, ram_percent, ram_used_mb, ram_total_mb,
                        storage_used_percent, storage_free_gb,
                        battery_percent, battery_status, temperature_c, temperature_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (device_id, client_record_id) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        device_id,
                        str(item["clientRecordId"]),
                        to_iso_utc(item["occurredAt"]),
                        synced_at,
                        item["cpuPercent"],
                        item["ramPercent"],
                        item["ramUsedMb"],
                        item["ramTotalMb"],
                        item["storageUsedPercent"],
                        item["storageFreeGb"],
                        item["batteryPercent"],
                        item["batteryStatus"],
                        item["temperatureC"],
                        item["temperatureStatus"],
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    accepted["metricSamples"] += 1
                else:
                    duplicates += 1

            for item in system_events:
                cur = conn.execute(
                    """
                    INSERT INTO system_events (
                        id, device_id, client_record_id, occurred_at, synced_at,
                        log_source, event_code, severity, provider_name, summary
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (device_id, client_record_id) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        device_id,
                        str(item["clientRecordId"]),
                        to_iso_utc(item["occurredAt"]),
                        synced_at,
                        item["logSource"],
                        item["eventCode"],
                        item["severity"],
                        item.get("providerName"),
                        item["summary"],
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    accepted["systemEvents"] += 1
                else:
                    duplicates += 1

            for item in software_changes:
                cur = conn.execute(
                    """
                    INSERT INTO installed_software (
                        id, device_id, client_record_id, occurred_at, synced_at,
                        action, software_name, version, publisher
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (device_id, client_record_id) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        device_id,
                        str(item["clientRecordId"]),
                        to_iso_utc(item["occurredAt"]),
                        synced_at,
                        item["action"],
                        item["softwareName"],
                        item.get("version"),
                        item.get("publisher"),
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    accepted["softwareChanges"] += 1
                else:
                    duplicates += 1

            for item in software_updates:
                cur = conn.execute(
                    """
                    INSERT INTO software_updates (
                        id, device_id, client_record_id, occurred_at, synced_at,
                        update_type, title, version, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (device_id, client_record_id) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        device_id,
                        str(item["clientRecordId"]),
                        to_iso_utc(item["occurredAt"]),
                        synced_at,
                        item["updateType"],
                        item["title"],
                        item.get("version"),
                        item["status"],
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    accepted["softwareUpdates"] += 1
                else:
                    duplicates += 1

            conn.execute(
                """
                INSERT INTO sync_queue (id, device_id, batch_id, received_at, accepted_counts, status)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (batch_id) DO NOTHING
                """,
                (
                    str(uuid.uuid4()),
                    device_id,
                    batch_id,
                    synced_at,
                    json.dumps(accepted),
                    "completed",
                ),
            )

            conn.execute(
                """
                UPDATE devices
                SET last_seen_at = ?, last_sync_at = ?, connection_state = ?
                WHERE id = ?
                """,
                (synced_at, synced_at, "online", device_id),
            )

        return accepted, duplicates
