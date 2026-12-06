"""Refresh persisted online/stale/offline labels using configured thresholds."""
from datetime import datetime, timezone
from app.core.config import Settings, get_settings
from app.core.security import parse_iso_utc
from app.db.client import DatabaseClient, get_db_client


def run(db: DatabaseClient | None = None, settings: Settings | None = None) -> int:
    database, cfg = db or get_db_client(), settings or get_settings()
    stale_after, offline_after = cfg.device_stale_after_seconds, cfg.device_offline_after_seconds
    if stale_after is None or offline_after is None or stale_after <= 0 or offline_after <= stale_after:
        return 0
    now = datetime.now(timezone.utc)
    changed = 0
    with database.connection() as conn:
        rows = conn.execute("SELECT id, last_seen_at, connection_state FROM devices WHERE is_active = ?", (database.bool_val(True),)).fetchall()
        for row in rows:
            if not row["last_seen_at"]:
                state = "offline"
            else:
                age = max(0, (now - parse_iso_utc(row["last_seen_at"])).total_seconds())
                state = "offline" if age >= offline_after else "stale" if age >= stale_after else "online"
            if state != row["connection_state"]:
                conn.execute("UPDATE devices SET connection_state = ? WHERE id = ?", (state, row["id"]))
                changed += 1
    return changed
