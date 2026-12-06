"""Build a minimal, owner-scoped, evidence-only context for the assistant."""

import json

from app.core.exceptions import AppError
from app.db.client import DatabaseClient
from app.core.security import parse_iso_utc, to_iso_utc, utc_now
from app.modules.telemetry.device_status import device_connection_state


class ContextBuilder:
    def __init__(self, db: DatabaseClient) -> None:
        self.db = db

    def build(self, user_id: str, session_id: str) -> dict:
        with self.db.connection() as conn:
            session = conn.execute(
                "SELECT id, user_id, device_id, diagnostic_session_id FROM chat_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            ).fetchone()
            if session is None:
                raise AppError(404, "NOT_FOUND", "Chat session not found.")
            device = conn.execute(
                "SELECT id, connection_state, last_seen_at, last_sync_at FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1",
                (user_id, self.db.bool_val(True)),
            ).fetchone()
            if device is None:
                raise AppError(409, "DEVICE_NOT_LINKED", "No linked device is available.")
            device_id = device["id"]
            device_context_changed = session["device_id"] != device_id
            diagnostic_session_id = session["diagnostic_session_id"]
            if diagnostic_session_id:
                linked_diagnostic = conn.execute(
                    "SELECT id FROM diagnostic_sessions WHERE id = ? AND user_id = ? AND device_id = ?",
                    (diagnostic_session_id, user_id, device_id),
                ).fetchone()
                if linked_diagnostic is None:
                    # Keep the account-owned conversation, but do not mix a
                    # diagnostic tied to a previously linked device into the
                    # current device's telemetry context.
                    diagnostic_session_id = None
                    device_context_changed = True
            metric = conn.execute(
                "SELECT occurred_at, cpu_percent, ram_percent, storage_used_percent, battery_percent, battery_status, temperature_c, temperature_status FROM metric_samples WHERE device_id = ? ORDER BY occurred_at DESC LIMIT 1",
                (device["id"],),
            ).fetchone()
            metric_history = conn.execute(
                "SELECT occurred_at, cpu_percent, ram_percent, storage_used_percent "
                "FROM metric_samples WHERE device_id = ? ORDER BY occurred_at DESC LIMIT 12",
                (device["id"],),
            ).fetchall()
            events = conn.execute(
                "SELECT occurred_at, log_source, event_code, severity, provider_name, summary FROM system_events WHERE device_id = ? ORDER BY occurred_at DESC LIMIT 5",
                (device_id,),
            ).fetchall()
            findings_sql = "SELECT f.classification, f.confidence_level, f.title, f.explanation, f.evidence, f.checked_items, f.unchecked_items FROM diagnostic_findings f JOIN diagnostic_sessions s ON s.id = f.session_id WHERE s.device_id = ?"
            findings_params: tuple = (device_id,)
            if diagnostic_session_id:
                findings_sql += " AND s.id = ? ORDER BY s.created_at DESC LIMIT 5"
                findings_params = (device_id, diagnostic_session_id)
            else:
                findings_sql += " ORDER BY s.created_at DESC LIMIT 5"
            findings = conn.execute(findings_sql, findings_params).fetchall()
            check_rows = conn.execute(
                "SELECT t.check_key, t.status, t.raw_findings, t.observed_at "
                "FROM diagnostic_tasks t JOIN diagnostic_sessions s ON s.id = t.session_id "
                "WHERE s.device_id = ? AND t.status = 'completed' "
                "ORDER BY t.observed_at DESC LIMIT 5",
                (device_id,),
            ).fetchall()
            messages = conn.execute(
                "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY created_at DESC, id DESC LIMIT 16",
                (session_id,),
            ).fetchall()
        current_time = utc_now()
        metric_time = parse_iso_utc(metric["occurred_at"]) if metric and metric["occurred_at"] else None
        device_state, device_is_stale = device_connection_state(dict(device))
        return {
            "latestMetric": dict(metric) if metric else None,
            "recentMetricHistory": [
                {
                    "observedAt": to_iso_utc(parse_iso_utc(row["occurred_at"])),
                    "cpuPercent": row["cpu_percent"],
                    "ramPercent": row["ram_percent"],
                    "storageUsedPercent": row["storage_used_percent"],
                }
                for row in reversed(metric_history)
            ],
            "deviceStatus": {
                "connectionState": device_state,
                "isStale": device_is_stale,
                "lastSeenAt": to_iso_utc(parse_iso_utc(device["last_seen_at"])) if device["last_seen_at"] else None,
                "lastSyncAt": to_iso_utc(parse_iso_utc(device["last_sync_at"])) if device["last_sync_at"] else None,
                "serverNow": to_iso_utc(current_time),
                "latestMeasurementAgeSeconds": max(0, int((current_time - metric_time).total_seconds())) if metric_time else None,
            },
            "diagnosticSessionId": diagnostic_session_id,
            "deviceContextChanged": device_context_changed,
            "recentEvents": [dict(row) for row in events],
            "recentFindings": [
                {**dict(row), **{key: self._json(row[key]) for key in ("evidence", "checked_items", "unchecked_items")}}
                for row in findings
            ],
            "recentAgentChecks": [
                {
                    "checkKey": row["check_key"],
                    "status": row["status"],
                    "observedAt": row["observed_at"],
                    "measurements": self._json(row["raw_findings"]),
                }
                for row in check_rows
            ],
            "conversationHistory": [
                {"role": str(row["role"]), "content": str(row["content"])}
                for row in reversed(messages)
            ],
        }

    @staticmethod
    def _json(value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except ValueError:
                return []
        return value or []
