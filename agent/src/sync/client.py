"""Outbound HTTPS sync client for the Windows 11 Agent (Phase 2 — P2-AG-06).

Talks to ``POST /v1/agent/heartbeat`` and ``POST /v1/agent/sync/batch`` with
``Authorization: Bearer <deviceToken>`` + ``X-Device-Id`` loaded from DPAPI
storage. Handles the three failure modes explicitly:

- ``401 TOKEN_INVALID`` -> stop syncing cleanly, log a notice, keep records.
- Transient network / 5xx failures -> leave records in SQLite and retry with
  exponential backoff (``FR-10``, zero data loss).
- Permanent rejection (4xx other than 401) -> stop without deleting records.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

import httpx

from config import AgentConfig, configure_agent_logger
from storage.credentials import CredentialStore, StoredDeviceCredentials
from storage.local_queue import KIND_TO_PAYLOAD_KEY, LocalQueue, QueueRecord

__all__ = [
    "FlushReport",
    "SyncAuthError",
    "SyncClient",
    "SyncError",
    "SyncRejectedError",
    "SyncTransientError",
]


class SyncError(RuntimeError):
    """Base class for sync failures."""


class SyncAuthError(SyncError):
    """401 TOKEN_INVALID (or missing credentials) — syncing must stop."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


class SyncTransientError(SyncError):
    """Network outage / 5xx — retry later, records stay queued."""


class SyncRejectedError(SyncError):
    """Permanent 4xx rejection — stop without deleting any record."""


@dataclass(frozen=True)
class FlushReport:
    """Outcome of one flush cycle over the local queue."""

    sent_batches: int = 0
    synced_records: int = 0
    stopped_reason: str | None = None  # auth_revoked | transient_error | rejected
    backoff_seconds: float = 0.0


def group_records(records: list[QueueRecord], batch_id: str) -> dict[str, Any]:
    """Group queue records into the POST /agent/sync/batch payload shape."""
    payload: dict[str, Any] = {"batchId": batch_id}
    for key in KIND_TO_PAYLOAD_KEY.values():
        payload[key] = []
    for record in records:
        payload[KIND_TO_PAYLOAD_KEY[record.kind]].append(record.payload)
    return payload


def _safe_json(response: httpx.Response) -> dict[str, Any]:
    """Parse a JSON envelope defensively (error bodies may be non-JSON)."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


class SyncClient:
    """Authenticated agent sync client with retry/backoff semantics."""

    def __init__(
        self,
        config: AgentConfig | None = None,
        credential_store: CredentialStore | None = None,
        transport: httpx.BaseTransport | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.config = config or AgentConfig.from_env()
        self.credential_store = credential_store or CredentialStore()
        self.transport = transport
        self.logger = logger or configure_agent_logger(self.config)
        self.auth_revoked = False
        self._failed_attempts = 0

    # ------------------------------------------------------------------ auth
    def _load_credentials(self) -> StoredDeviceCredentials:
        creds = self.credential_store.load()
        if creds is None:
            raise SyncAuthError("NOT_LINKED", "لا توجد بيانات اعتماد جهاز مرتبط.")
        return creds

    def mark_auth_revoked(self) -> None:
        """Stop all further syncing (called after a 401 TOKEN_INVALID)."""
        if not self.auth_revoked:
            self.logger.warning(
                "Device credentials rejected by server (401 TOKEN_INVALID) — "
                "syncing stopped cleanly; queued records are kept locally."
            )
        self.auth_revoked = True

    # ----------------------------------------------------------------- http
    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        creds = self._load_credentials()
        headers = {
            "Authorization": f"Bearer {creds.device_token}",
            "X-Device-Id": creds.device_id,
        }
        try:
            with httpx.Client(
                base_url=self.config.api_base_url,
                timeout=self.config.sync_timeout_seconds,
                transport=self.transport,
            ) as client:
                response = client.post(path, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise SyncTransientError(f"network error: {exc}") from exc

        if response.status_code == 401:
            body = response.json() if response.content else {}
            error = (body or {}).get("error") or {}
            raise SyncAuthError(
                str(error.get("code") or "TOKEN_INVALID"),
                str(error.get("message") or "اعتماد الجهاز غير صالح أو مُبطل."),
            )
        if response.status_code >= 500:
            raise SyncTransientError(f"server error {response.status_code}")
        if response.status_code != 200:
            body = response.json() if response.content else {}
            error = (body or {}).get("error") or {}
            raise SyncRejectedError(
                f"rejected with {response.status_code} "
                f"[{error.get('code', 'UNKNOWN')}] {error.get('message', '')}"
            )

        body = response.json()
        if not isinstance(body, dict) or not body.get("success"):
            raise SyncRejectedError("unexpected response envelope")
        return body.get("data") or {}

    def _get(self, path: str) -> dict[str, Any]:
        creds = self._load_credentials()
        headers = {"Authorization": f"Bearer {creds.device_token}", "X-Device-Id": creds.device_id}
        try:
            with httpx.Client(base_url=self.config.api_base_url, timeout=self.config.sync_timeout_seconds, transport=self.transport) as client:
                response = client.get(path, headers=headers)
        except httpx.HTTPError as exc:
            raise SyncTransientError(f"network error: {exc}") from exc
        body = _safe_json(response)
        if response.status_code == 401:
            error = body.get("error") or {}
            raise SyncAuthError(str(error.get("code") or "TOKEN_INVALID"), str(error.get("message") or "Device credential is invalid."))
        if response.status_code >= 500:
            raise SyncTransientError(f"server error {response.status_code}")
        if response.status_code != 200 or not body.get("success"):
            error = body.get("error") or {}
            raise SyncRejectedError(f"rejected with {response.status_code} [{error.get('code', 'UNKNOWN')}] {error.get('message', '')}")
        return body.get("data") or {}

    # ------------------------------------------------------------ endpoints
    def heartbeat(
        self,
        local_queue_size: int,
        sensor_availability: dict[str, str],
    ) -> dict[str, Any]:
        """POST /v1/agent/heartbeat (api-contract.md §6.1)."""
        from collectors.metrics import utc_now_iso

        payload = {
            "agentVersion": self.config.agent_version,
            "localQueueSize": max(int(local_queue_size), 0),
            "sensorAvailability": {
                "battery": sensor_availability.get("battery", "unavailable"),
                "temperature": sensor_availability.get("temperature", "unavailable"),
            },
            "timestamp": utc_now_iso(),
        }
        try:
            data = self._post("/agent/heartbeat", payload)
        except SyncAuthError:
            self.mark_auth_revoked()
            raise
        self._failed_attempts = 0
        return data

    def sync_batch(self, batch_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST /v1/agent/sync/batch (api-contract.md §6.2)."""
        body = {"batchId": batch_id, **payload}
        try:
            data = self._post("/agent/sync/batch", body)
        except SyncAuthError:
            self.mark_auth_revoked()
            raise
        return data

    def pending_tasks(self) -> dict[str, list[dict[str, Any]]]:
        """Poll approved diagnostic tasks; repair execution stays separately gated."""
        try:
            data = self._get("/agent/tasks/pending")
        except SyncAuthError:
            self.mark_auth_revoked()
            raise
        return {"diagnosticTasks": data.get("diagnosticTasks", []), "repairTasks": data.get("repairTasks", [])}

    def submit_diagnostic_result(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            result = self._post(f"/agent/tasks/{task_id}/diagnostic-result", payload)
        except SyncAuthError:
            self.mark_auth_revoked()
            raise
        return result

    def submit_repair_result(self, execution_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            result = self._post(f"/agent/repairs/{execution_id}/result", payload)
        except SyncAuthError:
            self.mark_auth_revoked()
            raise
        return result

    def workspace_tasks(self) -> list[dict[str, Any]]:
        try:
            data = self._get("/agent/workspace/tasks/pending")
            tasks = data.get("tasks", []) if isinstance(data, dict) else []
            return tasks if isinstance(tasks, list) else []
        except SyncAuthError:
            self.mark_auth_revoked()
            raise

    def submit_workspace_result(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._post(f"/agent/workspace/tasks/{task_id}/result", payload)
        except SyncAuthError:
            self.mark_auth_revoked()
            raise

    # --------------------------------------------------------------- flush
    @property
    def backoff_seconds(self) -> float:
        if self._failed_attempts <= 0:
            return 0.0
        return float(min(2**self._failed_attempts, self.config.sync_max_backoff_seconds))

    def flush(self, queue: LocalQueue, max_batches: int | None = None) -> FlushReport:
        """Send pending batches FIFO; purge only after server confirmation."""
        if self.auth_revoked:
            return FlushReport(stopped_reason="auth_revoked")

        sent_batches = 0
        synced_records = 0
        batch_ids = queue.pending_batch_ids()
        if max_batches is not None:
            batch_ids = batch_ids[:max_batches]

        for batch_id in batch_ids:
            records = queue.get_batch(batch_id)
            if not records:
                continue
            payload = group_records(records, batch_id)
            try:
                self.sync_batch(batch_id, payload)
            except SyncAuthError:
                return FlushReport(
                    sent_batches=sent_batches,
                    synced_records=synced_records,
                    stopped_reason="auth_revoked",
                )
            except SyncTransientError as exc:
                self._failed_attempts += 1
                self.logger.warning(
                    "Sync transient failure (attempt %s): %s — %s records kept in queue",
                    self._failed_attempts,
                    exc,
                    len(records),
                )
                return FlushReport(
                    sent_batches=sent_batches,
                    synced_records=synced_records,
                    stopped_reason="transient_error",
                    backoff_seconds=self.backoff_seconds,
                )
            except SyncRejectedError as exc:
                self.logger.error(
                    "Sync rejected by server, records kept: %s", exc
                )
                return FlushReport(
                    sent_batches=sent_batches,
                    synced_records=synced_records,
                    stopped_reason="rejected",
                )

            queue.confirm_batch(batch_id)  # purge only after confirmation
            sent_batches += 1
            synced_records += len(records)
            self._failed_attempts = 0

        if sent_batches:
            self.logger.info(
                "Sync flush complete: %s batches, %s records", sent_batches, synced_records
            )
        return FlushReport(sent_batches=sent_batches, synced_records=synced_records)
