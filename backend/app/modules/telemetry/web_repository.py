"""User-scoped read models for dashboard and metric history."""

from app.db.base_repository import BaseRepository


class TelemetryWebRepository(BaseRepository):
    def device(self, user_id: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (user_id, self.db.bool_val(True))).fetchone()
        return dict(row) if row else None

    def latest_metric(self, device_id: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM metric_samples WHERE device_id = ? ORDER BY occurred_at DESC LIMIT 1", (device_id,)).fetchone()
        return dict(row) if row else None

    def metric_page(self, device_id: str, start: str | None, end: str | None, page: int, limit: int) -> tuple[list[dict], int]:
        clauses, params = ["device_id = ?"], [device_id]
        if start:
            clauses.append("occurred_at >= ?"); params.append(start)
        if end:
            clauses.append("occurred_at <= ?"); params.append(end)
        where = " AND ".join(clauses)
        with self.db.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n FROM metric_samples WHERE {where}", tuple(params)).fetchone()["n"]
            rows = conn.execute(f"SELECT * FROM metric_samples WHERE {where} ORDER BY occurred_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
        return [dict(row) for row in rows], int(total)

    def metric_aggregate(self, device_id: str, start: str | None, end: str | None) -> dict:
        clauses, params = ["device_id = ?"], [device_id]
        if start:
            clauses.append("occurred_at >= ?"); params.append(start)
        if end:
            clauses.append("occurred_at <= ?"); params.append(end)
        with self.db.connection() as conn:
            row = conn.execute(f"SELECT AVG(cpu_percent) AS cpu_avg, AVG(ram_percent) AS ram_avg, MIN(storage_free_gb) AS storage_min FROM metric_samples WHERE {' AND '.join(clauses)}", tuple(params)).fetchone()
        return dict(row)

    def dashboard_extras(self, device_id: str, user_id: str) -> dict:
        with self.db.connection() as conn:
            unread = conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND is_read = ?", (user_id, self.db.bool_val(False))).fetchone()["n"]
            issues = conn.execute("SELECT COUNT(*) AS n FROM diagnostic_findings f JOIN diagnostic_sessions s ON s.id = f.session_id WHERE s.device_id = ? AND f.classification = ? AND s.status IN ('running','needs_more_checks')", (device_id, "confirmed_issue")).fetchone()["n"]
            approvals = conn.execute("SELECT COUNT(*) AS n FROM repair_proposals WHERE device_id = ? AND status = ?", (device_id, "pending_approval")).fetchone()["n"]
            alerts = conn.execute("SELECT * FROM notifications WHERE device_id = ? ORDER BY created_at DESC LIMIT 5", (device_id,)).fetchall()
            diagnostics = conn.execute("SELECT id, device_id, status, trigger_source, summary, created_at, completed_at FROM diagnostic_sessions WHERE device_id = ? ORDER BY created_at DESC LIMIT 5", (device_id,)).fetchall()
            repairs = conn.execute("SELECT id, device_id, session_id, action_key, title, status, created_at FROM repair_proposals WHERE device_id = ? ORDER BY created_at DESC LIMIT 5", (device_id,)).fetchall()
        return {"unread": int(unread), "issues": int(issues), "approvals": int(approvals), "alerts": [dict(r) for r in alerts], "diagnostics": [dict(r) for r in diagnostics], "repairs": [dict(r) for r in repairs]}
