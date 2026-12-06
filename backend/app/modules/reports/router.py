"""User-scoped periodic reports and notification APIs."""
from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.core.security import to_iso_utc, utc_now
from app.db.client import DatabaseClient, get_db_client

router = APIRouter(tags=["Reports & Notifications"])


def _camel(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        bits = key.split("_"); name = bits[0] + "".join(x.title() for x in bits[1:])
        if isinstance(value, datetime): value = to_iso_utc(value)
        result[name] = value
    if "isRead" in result: result["isRead"] = bool(result["isRead"])
    if isinstance(result.get("changesSummary"), str):
        import json
        try: result["changesSummary"] = json.loads(result["changesSummary"])
        except ValueError: pass
    return result


def _owned_device(db: DatabaseClient, user_id: str) -> str:
    with db.connection() as conn:
        row = conn.execute("SELECT id FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (user_id, db.bool_val(True))).fetchone()
    if row is None: raise AppError(404, "NOT_FOUND", "No linked device.")
    return str(row["id"])


@router.get("/reports")
def list_reports(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), periodType: str | None = None, db: DatabaseClient = Depends(get_db_client)):
    device_id = _owned_device(db, user.user_id)
    if periodType not in (None, "daily", "weekly"): raise AppError(400, "VALIDATION_ERROR", "Invalid periodType.")
    where, params = "device_id = ?", [device_id]
    if periodType: where += " AND period_type = ?"; params.append(periodType)
    with db.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) AS n FROM periodic_reports WHERE {where}", tuple(params)).fetchone()["n"])
        rows = conn.execute(f"SELECT * FROM periodic_reports WHERE {where} ORDER BY period_start DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
    return {"success": True, "data": [_camel(dict(x)) for x in rows], "error": None, "meta": {"page": page, "limit": limit, "total": total}}


@router.get("/reports/{report_id}")
def get_report(report_id: str, user: Annotated[AuthenticatedUser, Depends(get_current_user)], db: DatabaseClient = Depends(get_db_client)):
    device_id = _owned_device(db, user.user_id)
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM periodic_reports WHERE id = ? AND device_id = ?", (report_id, device_id)).fetchone()
    if row is None: raise AppError(404, "NOT_FOUND", "Report not found.")
    return success_response(_camel(dict(row)))


@router.get("/notifications")
def list_notifications(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), unreadOnly: bool = False, severity: str | None = None, db: DatabaseClient = Depends(get_db_client)):
    device_id = _owned_device(db, user.user_id)
    if severity not in (None, "critical", "warning", "info"): raise AppError(400, "VALIDATION_ERROR", "Invalid severity.")
    where, params = "device_id = ? AND user_id = ?", [device_id, user.user_id]
    if unreadOnly: where += " AND is_read = ?"; params.append(db.bool_val(False))
    if severity: where += " AND severity = ?"; params.append(severity)
    with db.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) AS n FROM notifications WHERE {where}", tuple(params)).fetchone()["n"])
        unread = int(conn.execute("SELECT COUNT(*) AS n FROM notifications WHERE device_id = ? AND user_id = ? AND is_read = ?", (device_id, user.user_id, db.bool_val(False))).fetchone()["n"])
        rows = conn.execute(f"SELECT * FROM notifications WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
    return {"success": True, "data": [_camel(dict(x)) for x in rows], "error": None, "meta": {"page": page, "limit": limit, "total": total, "unreadCount": unread}}


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, user: Annotated[AuthenticatedUser, Depends(get_current_user)], db: DatabaseClient = Depends(get_db_client)):
    device_id = _owned_device(db, user.user_id); now = to_iso_utc(utc_now())
    with db.connection() as conn:
        cur = conn.execute("UPDATE notifications SET is_read = ?, read_at = COALESCE(read_at, ?) WHERE id = ? AND user_id = ? AND device_id = ?", (db.bool_val(True), now, notification_id, user.user_id, device_id))
        row = conn.execute("SELECT id, is_read, read_at FROM notifications WHERE id = ? AND user_id = ? AND device_id = ?", (notification_id, user.user_id, device_id)).fetchone()
    if row is None: raise AppError(404, "NOT_FOUND", "Notification not found.")
    return success_response({"id": row["id"], "isRead": bool(row["is_read"]), "readAt": row["read_at"]})


@router.patch("/notifications/read-all")
def mark_all_read(user: Annotated[AuthenticatedUser, Depends(get_current_user)], db: DatabaseClient = Depends(get_db_client)):
    device_id = _owned_device(db, user.user_id); now = to_iso_utc(utc_now())
    with db.connection() as conn:
        cur = conn.execute("UPDATE notifications SET is_read = ?, read_at = ? WHERE device_id = ? AND user_id = ? AND is_read = ?", (db.bool_val(True), now, device_id, user.user_id, db.bool_val(False)))
    return success_response({"updatedCount": cur.rowcount})
