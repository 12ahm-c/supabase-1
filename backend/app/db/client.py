"""Database connection and schema initialization for SQLite (local/test) & PostgreSQL (Supabase)."""

from contextlib import contextmanager
import sqlite3
from typing import Any, Iterator

from app.core.config import Settings, get_settings


SQLITE_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    revoked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    device_name TEXT NOT NULL,
    os_name TEXT NOT NULL,
    os_version TEXT NOT NULL,
    architecture TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    connection_state TEXT NOT NULL DEFAULT 'offline',
    last_seen_at TEXT,
    last_sync_at TEXT,
    linked_at TEXT NOT NULL,
    unlinked_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_devices_active_user
    ON devices (user_id)
    WHERE is_active = 1;

CREATE TABLE IF NOT EXISTS device_credentials (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS device_link_requests (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL UNIQUE,
    consent_confirmed INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metric_samples (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    synced_at TEXT NOT NULL,
    cpu_percent REAL,
    ram_percent REAL,
    ram_used_mb INTEGER,
    ram_total_mb INTEGER,
    storage_used_percent REAL,
    storage_free_gb REAL,
    battery_percent REAL,
    battery_status TEXT NOT NULL DEFAULT 'unavailable',
    temperature_c REAL,
    temperature_status TEXT NOT NULL DEFAULT 'unavailable',
    UNIQUE (device_id, client_record_id)
);

CREATE INDEX IF NOT EXISTS idx_metric_samples_device_occurred
    ON metric_samples (device_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS system_events (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    synced_at TEXT NOT NULL,
    log_source TEXT NOT NULL,
    event_code TEXT NOT NULL,
    severity TEXT NOT NULL,
    provider_name TEXT,
    summary TEXT NOT NULL,
    UNIQUE (device_id, client_record_id)
);

CREATE INDEX IF NOT EXISTS idx_system_events_device_occurred
    ON system_events (device_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS installed_software (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    synced_at TEXT NOT NULL,
    action TEXT NOT NULL,
    software_name TEXT NOT NULL,
    version TEXT,
    publisher TEXT,
    UNIQUE (device_id, client_record_id)
);

CREATE INDEX IF NOT EXISTS idx_installed_software_device_occurred
    ON installed_software (device_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS software_updates (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    synced_at TEXT NOT NULL,
    update_type TEXT NOT NULL,
    title TEXT NOT NULL,
    version TEXT,
    status TEXT NOT NULL,
    UNIQUE (device_id, client_record_id)
);

CREATE INDEX IF NOT EXISTS idx_software_updates_device_occurred
    ON software_updates (device_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS sync_queue (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    batch_id TEXT NOT NULL UNIQUE,
    received_at TEXT NOT NULL,
    accepted_counts TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_articles (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    symptoms_summary TEXT NOT NULL,
    diagnostic_guidance TEXT NOT NULL,
    safe_solutions_summary TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagnostic_sessions (
    id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, status TEXT NOT NULL,
    trigger_source TEXT NOT NULL, symptom_description TEXT, summary TEXT,
    created_at TEXT NOT NULL, completed_at TEXT
);
CREATE TABLE IF NOT EXISTS diagnostic_tasks (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE, check_key TEXT NOT NULL,
    parameters TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL, raw_findings TEXT,
    error_message TEXT, issued_at TEXT NOT NULL, observed_at TEXT
);
CREATE TABLE IF NOT EXISTS diagnostic_findings (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    classification TEXT NOT NULL, confidence_level TEXT NOT NULL, title TEXT NOT NULL,
    explanation TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '[]', checked_items TEXT NOT NULL DEFAULT '[]',
    unchecked_items TEXT NOT NULL DEFAULT '[]',
    knowledge_article_id TEXT REFERENCES knowledge_articles(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS repair_proposals (
    id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    finding_id TEXT REFERENCES diagnostic_findings(id) ON DELETE SET NULL, action_key TEXT NOT NULL,
    title TEXT NOT NULL, what_will_change TEXT NOT NULL, why_proposed TEXT NOT NULL,
    risks_and_side_effects TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS repair_approvals (
    id TEXT PRIMARY KEY, proposal_id TEXT NOT NULL UNIQUE REFERENCES repair_proposals(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, decision TEXT NOT NULL,
    acknowledged_risks INTEGER NOT NULL DEFAULT 0, risks_displayed_snapshot TEXT NOT NULL,
    note TEXT, decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS repair_executions (
    id TEXT PRIMARY KEY, proposal_id TEXT NOT NULL UNIQUE REFERENCES repair_proposals(id) ON DELETE CASCADE,
    approval_id TEXT NOT NULL UNIQUE REFERENCES repair_approvals(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE, action_key TEXT NOT NULL,
    status TEXT NOT NULL, issued_at TEXT NOT NULL, executed_at TEXT, verified_at TEXT,
    verification_status TEXT NOT NULL DEFAULT 'pending', before_state TEXT, after_state TEXT, error_message TEXT
);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE, severity TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL, reason TEXT NOT NULL, source TEXT NOT NULL,
    dedup_key TEXT, is_read INTEGER NOT NULL DEFAULT 0, read_at TEXT, created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_device_dedup ON notifications(device_id, dedup_key);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read_created ON notifications(user_id, is_read, created_at DESC);
CREATE TABLE IF NOT EXISTS periodic_reports (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE, period_type TEXT NOT NULL,
    period_start TEXT NOT NULL, period_end TEXT NOT NULL, health_summary TEXT NOT NULL,
    changes_summary TEXT NOT NULL DEFAULT '{}', faults_count INTEGER NOT NULL DEFAULT 0,
    repairs_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
    UNIQUE(device_id, period_type, period_start)
);
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    device_id TEXT REFERENCES devices(id) ON DELETE CASCADE, title TEXT NOT NULL,
    diagnostic_session_id TEXT REFERENCES diagnostic_sessions(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL, content TEXT NOT NULL, confidence_level TEXT,
    structured_data TEXT NOT NULL DEFAULT '{}',
    checked_items TEXT NOT NULL DEFAULT '[]', unchecked_items TEXT NOT NULL DEFAULT '[]',
    suggested_diagnostic_session_id TEXT REFERENCES diagnostic_sessions(id) ON DELETE SET NULL,
    suggested_proposal_id TEXT REFERENCES repair_proposals(id) ON DELETE SET NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_diagnostic_sessions_device_created ON diagnostic_sessions(device_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_diagnostic_tasks_device_status_issued ON diagnostic_tasks(device_id, status, issued_at, id);
CREATE INDEX IF NOT EXISTS idx_repair_proposals_device_created ON repair_proposals(device_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_repair_proposals_device_status_created ON repair_proposals(device_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_repair_executions_device_status_issued ON repair_executions(device_id, status, issued_at);
CREATE INDEX IF NOT EXISTS idx_periodic_reports_device_created ON periodic_reports(device_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_updated ON chat_sessions(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session_created ON chat_messages(session_id, created_at, id);
"""


class PostgresConnectionWrapper:
    """Thin psycopg connection wrapper normalizing '?' placeholders to '%s'."""

    def __init__(self, raw_conn: Any) -> None:
        self._conn = raw_conn

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> Any:
        pg_sql = sql.replace("?", "%s")
        return self._conn.execute(pg_sql, params)


class DatabaseClient:
    """Database manager supporting SQLite (local/test) and PostgreSQL (Supabase Staging/Prod)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.is_postgres = self._should_use_postgres(self.settings.database_url)
        self._sqlite_path = ""
        self._persistent_conn: sqlite3.Connection | None = None

        if not self.is_postgres:
            self._sqlite_path = self._resolve_sqlite_path(self.settings.database_url)
            if self._sqlite_path == ":memory:":
                self._persistent_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._persistent_conn.row_factory = sqlite3.Row
            self.init_local_schema()

    @staticmethod
    def _should_use_postgres(database_url: str) -> bool:
        return (
            database_url.startswith(("postgresql://", "postgres://"))
            and "postgres:postgres@localhost:54322" not in database_url
            and "<" not in database_url
        )

    @staticmethod
    def _resolve_sqlite_path(database_url: str) -> str:
        if database_url.startswith("sqlite:///"):
            return database_url.removeprefix("sqlite:///")
        if database_url == "sqlite:///:memory:":
            return ":memory:"
        return "./backend_local.db"

    def bool_val(self, value: bool) -> Any:
        """Return dialect-appropriate boolean literal."""
        return bool(value) if self.is_postgres else (1 if value else 0)

    def init_local_schema(self) -> None:
        """Ensure local SQLite tables and indexes exist."""
        with self.connection() as conn:
            conn.executescript(SQLITE_SCHEMA_SQL)
            conn.execute("DROP TABLE IF EXISTS workspace_tasks")
            conn.execute("DROP TABLE IF EXISTS workspace_directory_grants")
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(chat_messages)").fetchall()}
            if "structured_data" not in columns:
                conn.execute("ALTER TABLE chat_messages ADD COLUMN structured_data TEXT NOT NULL DEFAULT '{}' ")

    @contextmanager
    def connection(self) -> Iterator[Any]:
        """Yield a transaction-managed DB connection (SQLite or PostgreSQL)."""
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(self.settings.database_url, row_factory=dict_row)
            wrapper = PostgresConnectionWrapper(conn)
            try:
                yield wrapper
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return

        if self._persistent_conn is not None:
            conn = self._persistent_conn
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            return

        conn = sqlite3.connect(self._sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


_db_client: DatabaseClient | None = None


def get_db_client() -> DatabaseClient:
    """Return singleton DatabaseClient."""
    global _db_client
    if _db_client is None:
        _db_client = DatabaseClient(get_settings())
    return _db_client


def reset_db_client(settings: Settings | None = None) -> DatabaseClient:
    """Reset singleton DatabaseClient (used by tests)."""
    global _db_client
    _db_client = DatabaseClient(settings or get_settings())
    return _db_client
