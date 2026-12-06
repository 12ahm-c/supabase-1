"""Telemetry business logic for Agent heartbeat and idempotent batch ingestion."""

from typing import Any

from app.core.security import to_iso_utc, utc_now
from app.modules.telemetry.repository import TelemetryRepository
from app.modules.telemetry.schemas import HeartbeatRequest, SyncBatchRequest


class TelemetryService:
    """Service layer for /v1/agent/heartbeat and /v1/agent/sync/batch."""

    def __init__(self, repo: TelemetryRepository) -> None:
        self.repo = repo

    def record_heartbeat(self, device_id: str, payload: HeartbeatRequest) -> dict[str, Any]:
        """Record agent heartbeat and report pending task availability."""
        server_time = to_iso_utc(utc_now())
        assert server_time is not None
        self.repo.update_device_heartbeat(
            device_id=device_id,
            agent_version=payload.agentVersion,
            last_seen_at=server_time,
        )
        # Task queue endpoints are activated in Phases 4 & 5.
        return {
            "serverTime": server_time,
            "hasPendingTasks": False,
            "pendingTaskCount": 0,
        }

    def ingest_sync_batch(self, device_id: str, payload: SyncBatchRequest) -> dict[str, Any]:
        """Ingest telemetry batch idempotently by batchId and (device_id, clientRecordId)."""
        batch_id_str = str(payload.batchId)
        synced_at = to_iso_utc(utc_now())
        assert synced_at is not None

        total_items = (
            len(payload.metricSamples)
            + len(payload.systemEvents)
            + len(payload.softwareChanges)
            + len(payload.softwareUpdates)
        )

        existing = self.repo.get_existing_batch(device_id, batch_id_str)
        if existing is not None:
            return {
                "batchId": batch_id_str,
                "syncedAt": synced_at,
                "acceptedCounts": {
                    "metricSamples": 0,
                    "systemEvents": 0,
                    "softwareChanges": 0,
                    "softwareUpdates": 0,
                },
                "duplicateSkippedCount": total_items,
            }

        accepted, duplicates = self.repo.persist_sync_batch(
            device_id=device_id,
            batch_id=batch_id_str,
            synced_at=synced_at,
            metric_samples=[m.model_dump() for m in payload.metricSamples],
            system_events=[e.model_dump() for e in payload.systemEvents],
            software_changes=[s.model_dump() for s in payload.softwareChanges],
            software_updates=[u.model_dump() for u in payload.softwareUpdates],
        )

        return {
            "batchId": batch_id_str,
            "syncedAt": synced_at,
            "acceptedCounts": accepted,
            "duplicateSkippedCount": duplicates,
        }
