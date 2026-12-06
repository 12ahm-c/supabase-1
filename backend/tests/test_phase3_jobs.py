"""Phase 3 scheduled job idempotency and configured staleness checks."""
from datetime import datetime, timezone, timedelta
import uuid

from app.core.config import Settings
from app.db.client import DatabaseClient
from app.jobs.alert_dedup import run as run_alert_dedup
from app.jobs.device_staleness import run as run_staleness
from app.jobs.periodic_reports import run as run_reports


def _device(db: DatabaseClient, seen_at: str | None = None) -> str:
    user_id, device_id = str(uuid.uuid4()), str(uuid.uuid4())
    with db.connection() as conn:
        conn.execute("INSERT INTO profiles (id,email,password_hash,created_at) VALUES (?,?,?,?)", (user_id, f"{user_id}@example.test", "hash", "2026-01-01T00:00:00Z"))
        conn.execute("INSERT INTO devices (id,user_id,device_name,os_name,os_version,architecture,agent_version,is_active,last_seen_at,last_sync_at,linked_at,unlinked_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)", (device_id,user_id,"fixture","Windows 11","24H2","x64","1.0",db.bool_val(True),seen_at,None,"2026-01-01T00:00:00Z"))
    return device_id


def test_periodic_report_is_idempotent() -> None:
    db = DatabaseClient(Settings(DATABASE_URL="sqlite:///:memory:"))
    _device(db)
    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    assert run_reports(db, now) == 2
    assert run_reports(db, now) == 0


def test_critical_event_alert_deduplicates() -> None:
    db = DatabaseClient(Settings(DATABASE_URL="sqlite:///:memory:"))
    device_id = _device(db)
    with db.connection() as conn:
        conn.execute("INSERT INTO system_events (id,device_id,client_record_id,occurred_at,synced_at,log_source,event_code,severity,provider_name,summary) VALUES (?,?,?,?,?,?,?,?,?,?)", (str(uuid.uuid4()),device_id,str(uuid.uuid4()),"2026-12-04T11:00:00Z","2026-12-04T11:00:01Z","System","fixture","critical","fixture","MOCK_FIXTURE critical event"))
    assert run_alert_dedup(db) == 1
    assert run_alert_dedup(db) == 0


def test_staleness_job_requires_configured_thresholds_and_updates_state() -> None:
    db = DatabaseClient(Settings(DATABASE_URL="sqlite:///:memory:"))
    device_id = _device(db, (datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
    assert run_staleness(db, Settings()) == 0
    with db.connection() as conn:
        conn.execute("UPDATE devices SET connection_state = 'online' WHERE id = ?", (device_id,))
    assert run_staleness(db, Settings(DEVICE_STALE_AFTER_SECONDS=60, DEVICE_OFFLINE_AFTER_SECONDS=120)) == 1
    with db.connection() as conn:
        state = conn.execute("SELECT connection_state FROM devices WHERE id = ?", (device_id,)).fetchone()["connection_state"]
    assert state == "offline"
