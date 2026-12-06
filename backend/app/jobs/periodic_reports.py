"""Idempotently generate completed UTC daily and weekly reports."""
from datetime import datetime, timedelta, timezone
import json
import uuid
from app.core.security import to_iso_utc
from app.db.client import DatabaseClient, get_db_client


def _summary(conn, device_id: str, start: str, end: str) -> dict:
    result = {}
    for key, table in (("metricSamples", "metric_samples"), ("systemEvents", "system_events"), ("softwareChanges", "installed_software"), ("softwareUpdates", "software_updates"), ("diagnostics", "diagnostic_sessions"), ("repairs", "repair_proposals")):
        row = conn.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE device_id = ? AND occurred_at >= ? AND occurred_at < ?" if table not in ("diagnostic_sessions", "repair_proposals") else f"SELECT COUNT(*) AS n FROM {table} WHERE device_id = ? AND created_at >= ? AND created_at < ?", (device_id, start, end)).fetchone()
        result[key] = int(row["n"])
    faults = conn.execute("SELECT COUNT(*) AS n FROM system_events WHERE device_id = ? AND occurred_at >= ? AND occurred_at < ? AND severity IN ('error', 'critical')", (device_id, start, end)).fetchone()
    result["faults"] = int(faults["n"])
    return result


def run(db: DatabaseClient | None = None, now: datetime | None = None) -> int:
    database = db or get_db_client()
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    day_end = current.replace(hour=0, minute=0, second=0, microsecond=0)
    periods = [("daily", day_end - timedelta(days=1), day_end)]
    monday = day_end - timedelta(days=day_end.weekday())
    if current >= monday:
        periods.append(("weekly", monday - timedelta(days=7), monday))
    inserted = 0
    with database.connection() as conn:
        devices = conn.execute("SELECT id, user_id FROM devices WHERE is_active = ?", (database.bool_val(True),)).fetchall()
        for device in devices:
            for kind, start_dt, end_dt in periods:
                start, end = to_iso_utc(start_dt), to_iso_utc(end_dt)
                changes = _summary(conn, device["id"], start, end)
                health = f"Recorded {changes['metricSamples']} metric samples and {changes['systemEvents']} system events; automated health classification is unavailable."
                changes_value = json.dumps(changes)
                if database.is_postgres:
                    from psycopg.types.json import Jsonb
                    changes_value = Jsonb(changes)
                cur = conn.execute("INSERT INTO periodic_reports (id, user_id, device_id, period_type, period_start, period_end, health_summary, changes_summary, faults_count, repairs_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (device_id, period_type, period_start) DO NOTHING", (str(uuid.uuid4()), device["user_id"], device["id"], kind, start, end, health, changes_value, changes["faults"], changes["repairs"], to_iso_utc(current)))
                inserted += max(cur.rowcount or 0, 0)
    return inserted
