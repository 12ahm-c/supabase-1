"""Create one owner notification per distinct critical collected event."""
import uuid
from app.core.security import to_iso_utc, utc_now
from app.db.client import DatabaseClient, get_db_client


def run(db: DatabaseClient | None = None) -> int:
    database = db or get_db_client()
    now = to_iso_utc(utc_now())
    with database.connection() as conn:
        events = conn.execute("SELECT e.id, e.device_id, e.client_record_id, e.summary, d.user_id FROM system_events e JOIN devices d ON d.id = e.device_id WHERE e.severity = ?", ("critical",)).fetchall()
        created = 0
        for event in events:
            key = f"system-event:{event['client_record_id']}"
            result = conn.execute("INSERT INTO notifications (id, user_id, device_id, severity, title, body, reason, source, dedup_key, is_read, read_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?) ON CONFLICT (device_id, dedup_key) DO NOTHING", (str(uuid.uuid4()), event["user_id"], event["device_id"], "critical", event["summary"][:256], event["summary"], "A critical Windows event was recorded.", "Windows Event Log", key, database.bool_val(False), now))
            created += max(result.rowcount or 0, 0)
    return created
