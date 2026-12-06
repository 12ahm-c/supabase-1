"""User-scoped history endpoints."""
from typing import Annotated
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, get_db_client
from app.core.security import parse_iso_utc, to_iso_utc

router = APIRouter(prefix="/history", tags=["History"])


def _page(conn, sql: str, params: list, page: int, limit: int):
    total = int(conn.execute(f"SELECT COUNT(*) AS n FROM ({sql}) AS q", tuple(params)).fetchone()["n"])
    rows = conn.execute(f"SELECT * FROM ({sql}) AS q ORDER BY occurred_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["occurredAt"] = to_iso_utc(parse_iso_utc(item.pop("occurred_at")))
        item["entryType"] = item.pop("entry_type")
        item["source"] = item.pop("source_name")
        item["title"] = item.pop("title")
        result.append(item)
    return result, {"page": page, "limit": limit, "total": total}


def _device(conn, user_id: str, db: DatabaseClient) -> str:
    row = conn.execute("SELECT id FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (user_id, db.bool_val(True))).fetchone()
    if row is None: raise AppError(404, "NOT_FOUND", "No linked device.")
    return str(row["id"])


def _validate_range(start: str | None, end: str | None) -> tuple[str | None, str | None]:
    values = []
    for value in (start, end):
        if value is None:
            values.append(None)
            continue
        try:
            aware = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if aware.tzinfo is None or aware.utcoffset() is None:
                raise ValueError("timezone required")
            parsed = parse_iso_utc(aware)
            if "T" not in value:
                raise ValueError("timestamp required")
            values.append(to_iso_utc(parsed))
        except (TypeError, ValueError):
            raise AppError(400, "VALIDATION_ERROR", "Invalid timestamp filter.") from None
    if values[0] and values[1] and values[0] > values[1]:
        raise AppError(400, "VALIDATION_ERROR", "from must be earlier than to.")
    return values[0], values[1]


@router.get("/faults-repairs")
def faults_repairs(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), entryType: str = "all", from_: Annotated[str | None, Query(alias="from")] = None, to: str | None = None, db: DatabaseClient = Depends(get_db_client)):
    if entryType not in {"all", "fault", "diagnostic", "repair"}: raise AppError(400, "VALIDATION_ERROR", "Invalid entryType.")
    from_, to = _validate_range(from_, to)
    with db.connection() as conn:
        device_id = _device(conn, user.user_id, db)
        chunks, params = [], []
        if entryType in ("all", "fault"):
            chunks.append("SELECT occurred_at, 'fault' AS entry_type, log_source AS source_name, summary AS title, severity AS status FROM system_events WHERE device_id = ? AND severity IN ('warning','error','critical')"); params.append(device_id)
        if entryType in ("all", "diagnostic"):
            chunks.append("SELECT created_at AS occurred_at, 'diagnostic' AS entry_type, trigger_source AS source_name, COALESCE(summary, status) AS title, status FROM diagnostic_sessions WHERE device_id = ?"); params.append(device_id)
        if entryType in ("all", "repair"):
            chunks.append("SELECT created_at AS occurred_at, 'repair' AS entry_type, action_key AS source_name, title, status FROM repair_proposals WHERE device_id = ?"); params.append(device_id)
        sql = " UNION ALL ".join(chunks)
        if from_:
            sql = f"SELECT * FROM ({sql}) AS base WHERE occurred_at >= ?"; params.append(from_)
        if to:
            sql = f"SELECT * FROM ({sql}) AS base WHERE occurred_at <= ?"; params.append(to)
        rows, meta = _page(conn, sql, params, page, limit)
    return {"success": True, "data": rows, "error": None, "meta": meta}


@router.get("/software-updates")
def software_updates(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), category: str = "all", search: str | None = None, from_: Annotated[str | None, Query(alias="from")] = None, to: str | None = None, db: DatabaseClient = Depends(get_db_client)):
    if category not in {"all", "installed_software", "software_updates"}: raise AppError(400, "VALIDATION_ERROR", "Invalid category.")
    from_, to = _validate_range(from_, to)
    with db.connection() as conn:
        device_id = _device(conn, user.user_id, db)
        chunks, params = [], []
        if category in ("all", "installed_software"):
            chunks.append("SELECT occurred_at, 'installed_software' AS category, action AS status, software_name AS title, version, publisher FROM installed_software WHERE device_id = ?"); params.append(device_id)
        if category in ("all", "software_updates"):
            chunks.append("SELECT occurred_at, 'software_updates' AS category, status, title, version, update_type AS publisher FROM software_updates WHERE device_id = ?"); params.append(device_id)
        sql = " UNION ALL ".join(chunks)
        filters = []
        if search:
            filters.append("lower(title) LIKE ?"); params.append(f"%{search.lower()}%")
        if from_:
            filters.append("occurred_at >= ?"); params.append(from_)
        if to:
            filters.append("occurred_at <= ?"); params.append(to)
        if filters: sql = f"SELECT * FROM ({sql}) AS base WHERE {' AND '.join(filters)}"
        total = int(conn.execute(f"SELECT COUNT(*) AS n FROM ({sql}) q", tuple(params)).fetchone()["n"])
        rows = conn.execute(f"SELECT * FROM ({sql}) q ORDER BY occurred_at DESC LIMIT ? OFFSET ?", tuple(params + [limit, (page - 1) * limit])).fetchall()
    result = []
    for row in rows:
        item = dict(row); item["occurredAt"] = to_iso_utc(parse_iso_utc(item.pop("occurred_at"))); item["category"] = item["category"]
        result.append(item)
    return {"success": True, "data": result, "error": None, "meta": {"page": page, "limit": limit, "total": total}}
