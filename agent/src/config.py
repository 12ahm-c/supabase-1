"""Windows 11 Companion Agent configuration and rotating log setup."""

from dataclasses import dataclass, field
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import sys

try:
    from agent_build_config import API_BASE_URL as BUILD_API_BASE_URL, AGENT_VERSION as BUILD_AGENT_VERSION
except ImportError:
    BUILD_API_BASE_URL = None
    BUILD_AGENT_VERSION = None


SENSITIVE_LOG_PATTERN = re.compile(
    r"(dev_tok_[A-Za-z0-9_\-]+|Bearer\s+[A-Za-z0-9._\-]+|[A-Z0-9]{4}-[A-Z0-9]{4})",
    re.IGNORECASE,
)

# Numeric periods below are PROVISIONAL development defaults only:
# api-contract.md §15.1 Open Question 2 states that measurement intervals and
# stale/offline thresholds are not yet fixed by Cahier_charge.md. Every value is
# therefore overridable through AGENT_* environment variables and must be
# re-calibrated once the approved values are supplied.
DEFAULT_EVENT_LOG_SOURCES = ("System", "Application")
DEFAULT_EVENT_SEVERITIES = ("error", "critical")


class SecretScrubbingFilter(logging.Filter):
    """Scrub device tokens, bearer headers, and linking codes from Agent logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = SENSITIVE_LOG_PATTERN.sub("[REDACTED]", record.msg)
        return True


def default_data_dir() -> Path:
    """User-scoped application data directory (least privilege, no admin needed)."""
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".smart_pc_technician")
    return Path(local_app_data) / "SmartPCTechnician"


def _env_int(name: str, default: int) -> int:
    """Read a positive integer env var, falling back to default when invalid."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _env_float(name: str, default: float) -> float:
    """Read a positive float env var, falling back to default when invalid."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def _env_csv(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated env var.

    An explicitly empty value clears the list (e.g. no severity filter);
    an unset variable keeps the default.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    return tuple(part.strip() for part in raw.split(",") if part.strip())


@dataclass(frozen=True)
class AgentConfig:
    """Runtime configuration for the Windows 11 Agent."""

    api_base_url: str
    agent_version: str
    log_dir: Path
    log_max_bytes: int
    log_backup_count: int

    # Local storage (offline queue lives in SQLite under the user data dir).
    data_dir: Path = field(default_factory=default_data_dir)
    queue_db_path: Path = field(default_factory=lambda: default_data_dir() / "queue.db")

    # Scheduling periods — provisional defaults, env-overridable (§15.1 OQ-2).
    metrics_interval_seconds: int = 60
    events_interval_seconds: int = 300
    software_interval_seconds: int = 3600
    heartbeat_interval_seconds: int = 60
    sync_interval_seconds: int = 60

    # Sync client behaviour.
    sync_timeout_seconds: float = 30.0
    sync_batch_max_items: int = 100
    sync_max_backoff_seconds: int = 300

    # Data-driven Windows event scope (approved Event IDs pending ressources/).
    event_log_sources: tuple[str, ...] = DEFAULT_EVENT_LOG_SOURCES
    event_severities: tuple[str, ...] = DEFAULT_EVENT_SEVERITIES
    event_codes: tuple[str, ...] = ()
    event_provider_names: tuple[str, ...] = ()
    event_max_per_cycle: int = 50

    # Software/update collection limits.
    software_update_max: int = 50

    @classmethod
    def from_env(cls) -> "AgentConfig":
        data_dir = default_data_dir()
        packaged_config = Path(sys.executable).resolve().with_name("agent-config.json") if getattr(sys, "frozen", False) else None
        packaged_api_base_url = None
        if packaged_config and packaged_config.is_file():
            try:
                config_data = json.loads(packaged_config.read_text(encoding="utf-8-sig"))
                candidate = config_data.get("apiBaseUrl") if isinstance(config_data, dict) else None
                if isinstance(candidate, str) and candidate.startswith(("https://", "http://localhost", "http://127.0.0.1")):
                    packaged_api_base_url = candidate.rstrip("/")
            except (OSError, ValueError):
                packaged_api_base_url = None
        env_log_dir = os.environ.get("AGENT_LOG_DIR", "").strip()
        env_queue_db = os.environ.get("AGENT_QUEUE_DB", "").strip()
        return cls(
            api_base_url=(os.environ.get("AGENT_API_BASE_URL", "").strip() or packaged_api_base_url or BUILD_API_BASE_URL or "http://localhost:8000/v1").rstrip("/"),
            agent_version=os.environ.get("AGENT_VERSION", BUILD_AGENT_VERSION or "1.0.0"),
            log_dir=Path(env_log_dir) if env_log_dir else data_dir / "logs",
            log_max_bytes=_env_int("AGENT_LOG_MAX_BYTES", 1_048_576),
            log_backup_count=_env_int("AGENT_LOG_BACKUP_COUNT", 3),
            data_dir=data_dir,
            queue_db_path=Path(env_queue_db) if env_queue_db else data_dir / "queue.db",
            metrics_interval_seconds=_env_int("AGENT_METRICS_INTERVAL_SECONDS", 60),
            events_interval_seconds=_env_int("AGENT_EVENTS_INTERVAL_SECONDS", 300),
            software_interval_seconds=_env_int("AGENT_SOFTWARE_INTERVAL_SECONDS", 3600),
            heartbeat_interval_seconds=_env_int("AGENT_HEARTBEAT_INTERVAL_SECONDS", 60),
            sync_interval_seconds=_env_int("AGENT_SYNC_INTERVAL_SECONDS", 60),
            sync_timeout_seconds=_env_float("AGENT_SYNC_TIMEOUT_SECONDS", 30.0),
            sync_batch_max_items=_env_int("AGENT_SYNC_BATCH_MAX_ITEMS", 100),
            sync_max_backoff_seconds=_env_int("AGENT_SYNC_MAX_BACKOFF_SECONDS", 300),
            event_log_sources=_env_csv("AGENT_EVENT_LOG_SOURCES", DEFAULT_EVENT_LOG_SOURCES),
            event_severities=_env_csv("AGENT_EVENT_SEVERITIES", DEFAULT_EVENT_SEVERITIES),
            event_codes=_env_csv("AGENT_EVENT_CODES", ()),
            event_provider_names=_env_csv("AGENT_EVENT_PROVIDER_NAMES", ()),
            event_max_per_cycle=_env_int("AGENT_EVENT_MAX_PER_CYCLE", 50),
            software_update_max=_env_int("AGENT_SOFTWARE_UPDATE_MAX", 50),
        )


def configure_agent_logger(config: AgentConfig | None = None) -> logging.Logger:
    """Create rotating file logger with secret scrubbing."""
    cfg = config or AgentConfig.from_env()
    logger = logging.getLogger("smart_pc_agent")
    if logger.handlers:
        if config is None:
            return logger
        for existing in list(logger.handlers):
            existing.close()
            logger.removeHandler(existing)

    cfg.log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        cfg.log_dir / "agent.log",
        maxBytes=cfg.log_max_bytes,
        backupCount=cfg.log_backup_count,
        encoding="utf-8",
    )
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handler.setFormatter(formatter)
    handler.addFilter(SecretScrubbingFilter())

    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
