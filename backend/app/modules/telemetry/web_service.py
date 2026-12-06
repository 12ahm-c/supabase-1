"""Dashboard and metric read services."""

from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import parse_iso_utc, to_iso_utc
from app.modules.telemetry.device_status import device_connection_state
from app.modules.telemetry.web_repository import TelemetryWebRepository


def _camel_metric(row: dict | None, state: str, stale: bool) -> dict | None:
    if row is None:
        return None
    mapping = {"id": "id", "device_id": "deviceId", "occurred_at": "occurredAt", "synced_at": "syncedAt", "cpu_percent": "cpuPercent", "ram_percent": "ramPercent", "ram_used_mb": "ramUsedMb", "ram_total_mb": "ramTotalMb", "storage_used_percent": "storageUsedPercent", "storage_free_gb": "storageFreeGb", "battery_percent": "batteryPercent", "battery_status": "batteryStatus", "temperature_c": "temperatureC", "temperature_status": "temperatureStatus"}
    result = {mapping[k]: v for k, v in row.items() if k in mapping}
    for key in ("occurredAt", "syncedAt"):
        if result.get(key): result[key] = to_iso_utc(parse_iso_utc(result[key]))
    result.update(connectionState=state, isStale=stale)
    return result


def _camel_row(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        parts = key.split("_")
        name = parts[0] + "".join(p.title() for p in parts[1:])
        if isinstance(value, datetime): value = to_iso_utc(value)
        if key in ("created_at", "completed_at", "read_at", "period_start", "period_end") and value:
            value = to_iso_utc(parse_iso_utc(value))
        result[name] = value
    if "isRead" in result: result["isRead"] = bool(result["isRead"])
    return result


class TelemetryWebService:
    def __init__(self, repo: TelemetryWebRepository, settings: Settings | None = None):
        self.repo = repo
        self.settings = settings or get_settings()

    def _device_state(self, device: dict) -> tuple[str, bool]:
        return device_connection_state(device, self.settings)

    def dashboard(self, user_id: str) -> dict[str, Any]:
        device = self.repo.device(user_id)
        if device is None: return {"hasLinkedDevice": False, "deviceStatus": None, "latestMetrics": None, "activeIssuesCount": 0, "unreadAlertsCount": 0, "recentAlerts": [], "recentDiagnostics": [], "recentRepairs": [], "pendingApprovalsCount": 0}
        state, stale = self._device_state(device)
        extras = self.repo.dashboard_extras(device["id"], user_id)
        status = {"deviceId": device["id"], "deviceName": device["device_name"], "connectionState": state, "isStale": stale, "lastSeenAt": device.get("last_seen_at"), "lastSyncAt": device.get("last_sync_at"), "overallHealth": "unknown"}
        status["lastSeenAt"] = to_iso_utc(parse_iso_utc(status["lastSeenAt"])) if status["lastSeenAt"] else None
        status["lastSyncAt"] = to_iso_utc(parse_iso_utc(status["lastSyncAt"])) if status["lastSyncAt"] else None
        return {"hasLinkedDevice": True, "deviceStatus": status, "latestMetrics": _camel_metric(self.repo.latest_metric(device["id"]), state, stale), "activeIssuesCount": extras["issues"], "unreadAlertsCount": extras["unread"], "recentAlerts": [_camel_row(x) for x in extras["alerts"]], "recentDiagnostics": [_camel_row(x) for x in extras["diagnostics"]], "recentRepairs": [_camel_row(x) for x in extras["repairs"]], "pendingApprovalsCount": extras["approvals"]}

    def latest(self, user_id: str) -> dict:
        device = self.repo.device(user_id)
        if device is None: raise AppError(404, "NOT_FOUND", "No linked device.")
        state, stale = self._device_state(device)
        row = self.repo.latest_metric(device["id"])
        if row is None: raise AppError(404, "NOT_FOUND", "No metric sample is available.")
        return _camel_metric(row, state, stale) or {}

    def history(self, user_id: str, start: str | None, end: str | None, page: int, limit: int) -> tuple[dict, dict]:
        device = self.repo.device(user_id)
        if device is None: raise AppError(404, "NOT_FOUND", "No linked device.")
        rows, total = self.repo.metric_page(device["id"], start, end, page, limit)
        state, stale = self._device_state(device)
        samples = [_camel_metric(row, state, stale) for row in rows]
        values = [s for s in samples if s]
        aggregate = self.repo.metric_aggregate(device["id"], start, end)
        cpu_avg = aggregate["cpu_avg"]
        ram_avg = aggregate["ram_avg"]
        return {"samples": values, "trendSummary": {"cpuAvgPercent": round(cpu_avg, 2) if cpu_avg is not None else None, "ramAvgPercent": round(ram_avg, 2) if ram_avg is not None else None, "storageFreeMinGb": aggregate["storage_min"], "transientSpikesFiltered": False}}, {"page": page, "limit": limit, "total": total}
