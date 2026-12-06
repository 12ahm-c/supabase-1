"""Single-process scheduler for Phase 3 reports, alerts, and staleness."""
import logging
import threading
from app.core.config import Settings
from app.db.client import DatabaseClient
from app.jobs import alert_dedup, device_staleness, periodic_reports

logger = logging.getLogger(__name__)


def run_once(db: DatabaseClient, settings: Settings) -> dict[str, int]:
    return {
        "reports": periodic_reports.run(db),
        "alerts": alert_dedup.run(db),
        "devicesUpdated": device_staleness.run(db, settings),
    }


def start_scheduler(db: DatabaseClient, settings: Settings) -> tuple[threading.Event, threading.Thread] | None:
    if not settings.reports_scheduler_enabled:
        return None
    stop = threading.Event()

    def work() -> None:
        while not stop.is_set():
            try:
                run_once(db, settings)
            except Exception:
                logger.exception("scheduled Phase 3 job failed")
            stop.wait(max(60, settings.reports_scheduler_interval_seconds))

    thread = threading.Thread(target=work, name="phase3-scheduler", daemon=True)
    thread.start()
    return stop, thread
