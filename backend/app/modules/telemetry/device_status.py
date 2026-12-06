"""Derive device freshness only from configured product thresholds."""

from datetime import datetime, timezone

from app.core.config import Settings, get_settings
from app.core.security import parse_iso_utc


def device_connection_state(device: dict, settings: Settings | None = None) -> tuple[str, bool]:
    cfg = settings or get_settings()
    last_seen = device.get("last_seen_at")
    if not last_seen:
        return "offline", False
    stale_after, offline_after = cfg.device_stale_after_seconds, cfg.device_offline_after_seconds
    if stale_after is None or offline_after is None:
        return "stale", True
    age = max(0, (datetime.now(timezone.utc) - parse_iso_utc(last_seen)).total_seconds())
    if age >= offline_after:
        return "offline", False
    if age >= stale_after:
        return "stale", True
    return "online", False
