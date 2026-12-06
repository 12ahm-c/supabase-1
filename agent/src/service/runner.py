"""Background monitoring service for the Windows 11 Agent (P2-AG-01).

Runs metric sampling, Windows event collection, software/update checks,
heartbeats, and batch sync on configurable intervals with **least
privileges** (user-level process — no permanent admin rights required).
Provides clean startup/shutdown (SIGINT/SIGTERM) and safe configuration
loading via :class:`config.AgentConfig`.
"""

from __future__ import annotations

import json
import logging
import signal
import threading
import time
from typing import Callable

from collectors.events import EventScope, EventsCollector
from collectors.metrics import MetricsCollector, utc_now_iso
from collectors.software import SoftwareCollector
from config import AgentConfig, configure_agent_logger
from storage.credentials import CredentialStore
from storage.local_queue import LocalQueue
from sync.client import SyncClient
from tasks.receiver import DiagnosticTaskReceiver

INVENTORY_STATE_KEY = "software.inventory"
INVENTORY_EPOCH_STATE_KEY = "software.inventory_epoch"
UPDATES_STATE_KEY = "software.updates_state"
EVENTS_SINCE_STATE_KEY = "events.since"


class AgentService:
    """Periodic monitoring loop: collect -> queue -> heartbeat -> flush."""

    def __init__(
        self,
        config: AgentConfig | None = None,
        queue: LocalQueue | None = None,
        sync_client: SyncClient | None = None,
        credential_store: CredentialStore | None = None,
        metrics_collector: MetricsCollector | None = None,
        events_collector: EventsCollector | None = None,
        software_collector: SoftwareCollector | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.config = config or AgentConfig.from_env()
        self.logger = logger or configure_agent_logger(self.config)
        self.credential_store = credential_store or CredentialStore()
        self.queue = queue or LocalQueue(self.config.queue_db_path)
        self.sync_client = sync_client or SyncClient(
            config=self.config,
            credential_store=self.credential_store,
            logger=self.logger,
        )
        self.metrics = metrics_collector or MetricsCollector()
        self.events = events_collector or EventsCollector(
            EventScope.from_config(self.config)
        )
        self.software = software_collector or SoftwareCollector()
        self.diagnostic_tasks = DiagnosticTaskReceiver(self.sync_client, self.queue)

        self._stop = threading.Event()
        self._last_sensor_availability: dict[str, str] = {
            "battery": "unavailable",
            "temperature": "unavailable",
        }

    # ------------------------------------------------------------- collectors
    def collect_metrics(self) -> None:
        """Sample performance metrics and buffer them in SQLite."""
        sample = self.metrics.collect()
        self._last_sensor_availability = sample.sensor_availability
        self.queue.enqueue("metric_sample", [sample.to_payload()])

    def collect_events(self) -> None:
        """Read approved Windows events since the last cursor and buffer them."""
        since = self.queue.state_get(EVENTS_SINCE_STATE_KEY)
        events = self.events.collect(since=since)
        if not events:
            return
        self.queue.enqueue("system_event", [event.to_payload() for event in events])
        # Persist cursor only after the records are safely queued; a crash
        # before this line re-reads the same events, which the deterministic
        # clientRecordId deduplicates locally and on the server.
        self.queue.state_set(EVENTS_SINCE_STATE_KEY, events[-1].occurredAt)

    def collect_software(self) -> None:
        """Diff installed software and reconcile update transitions."""
        previous_raw = self.queue.state_get(INVENTORY_STATE_KEY)
        previous = None if previous_raw is None else json.loads(previous_raw)
        epoch_raw = self.queue.state_get(INVENTORY_EPOCH_STATE_KEY)
        epoch = int(epoch_raw) if epoch_raw and epoch_raw.isdigit() else 0

        changes, current, new_epoch = self.software.collect_changes(previous, epoch)
        if changes:
            self.queue.enqueue("software_change", [change.to_payload() for change in changes])
        if previous is None or changes:
            self.queue.state_set(INVENTORY_STATE_KEY, json.dumps(current))
            self.queue.state_set(INVENTORY_EPOCH_STATE_KEY, str(new_epoch))

        updates_raw = self.queue.state_get(UPDATES_STATE_KEY)
        updates_state = {} if updates_raw is None else json.loads(updates_raw)
        updates, new_state = self.software.collect_updates(
            updates_state, limit=self.config.software_update_max
        )
        if updates:
            self.queue.enqueue("software_update", [update.to_payload() for update in updates])
        if updates or new_state != updates_state:
            self.queue.state_set(UPDATES_STATE_KEY, json.dumps(new_state))

    # ------------------------------------------------------------ sync steps
    def send_heartbeat(self) -> None:
        """POST /v1/agent/heartbeat unless the device is unlinked."""
        if self.sync_client.auth_revoked:
            return
        try:
            self.sync_client.heartbeat(
                local_queue_size=self.queue.pending_count(),
                sensor_availability=self._last_sensor_availability,
            )
        except Exception as exc:  # noqa: BLE001 - heartbeat never kills the loop
            self.logger.warning("heartbeat skipped: %s", exc)

    def flush_queue(self) -> None:
        """Push buffered batches; transient errors keep records for retry."""
        if self.sync_client.auth_revoked:
            return
        try:
            report = self.sync_client.flush(self.queue)
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("sync flush skipped: %s", exc)
            return
        if report.stopped_reason == "transient_error" and report.backoff_seconds:
            self.logger.info(
                "backing off %.0fs before next sync attempt", report.backoff_seconds
            )

    # --------------------------------------------------------------- running
    def run_once(self) -> None:
        """Execute one full collection + heartbeat + sync cycle."""
        self.collect_metrics()
        self.collect_events()
        self.collect_software()
        self.send_heartbeat()
        self._safe("diagnostic_tasks", self.diagnostic_tasks.run_once)
        self.flush_queue()

    def _intervals(self) -> dict[str, float]:
        return {
            "metrics": float(self.config.metrics_interval_seconds),
            "events": float(self.config.events_interval_seconds),
            "software": float(self.config.software_interval_seconds),
            "heartbeat": float(self.config.heartbeat_interval_seconds),
            "sync": float(self.config.sync_interval_seconds),
            "diagnostic_tasks": float(self.config.heartbeat_interval_seconds),
            "workspace_tasks": 5.0,
        }

    def _safe(self, name: str, action: Callable[[], None]) -> None:
        try:
            action()
        except Exception as exc:  # noqa: BLE001 - one failure must not stop the loop
            self.logger.exception("task %s failed: %s", name, exc)

    def stop(self) -> None:
        """Request a clean shutdown of the monitoring loop."""
        self._stop.set()

    def run(self) -> None:
        """Blocking monitoring loop with clean signal-based shutdown."""
        self._stop.clear()
        self.metrics.warmup()

        def _handle_signal(signum, _frame) -> None:
            self.logger.info("signal %s received — shutting down", signum)
            self.stop()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handle_signal)
            except (ValueError, OSError):
                pass  # not the main thread — stop() still works

        intervals = self._intervals()
        next_due = {name: 0.0 for name in intervals}  # first cycle runs immediately
        self.logger.info(
            "agent service started version=%s intervals=%s",
            self.config.agent_version,
            intervals,
        )

        actions: dict[str, Callable[[], None]] = {
            "metrics": self.collect_metrics,
            "events": self.collect_events,
            "software": self.collect_software,
            "heartbeat": self.send_heartbeat,
            "sync": self.flush_queue,
            "diagnostic_tasks": self.diagnostic_tasks.run_once,
            "workspace_tasks": self.diagnostic_tasks.run_workspace_once,
        }

        try:
            while not self._stop.is_set():
                now = time.monotonic()
                for name, interval in intervals.items():
                    if now >= next_due[name]:
                        next_due[name] = now + interval
                        self._safe(name, actions[name])
                self._stop.wait(timeout=1.0)
        finally:
            self.logger.info("agent service stopped cleanly")
