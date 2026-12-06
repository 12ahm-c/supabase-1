"""Privacy collection-scope endpoint aligned with docs/api-contract.md §12.1 for Screen 2."""

from typing import Annotated

from pydantic import BaseModel
from fastapi import APIRouter, Depends, status

from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.core.security import to_iso_utc, utc_now
from app.db.client import DatabaseClient, get_db_client

router = APIRouter(prefix="/privacy", tags=["Privacy"])


class DeleteDeviceDataRequest(BaseModel):
    confirmDeletion: bool

COLLECTION_SCOPE_PAYLOAD = {
    "collectedCategories": [
        {
            "category": "performance_metrics",
            "purpose": "مراقبة حالة CPU وRAM والتخزين والبطارية والحرارة واكتشاف التدهور",
        },
        {
            "category": "system_events",
            "purpose": "رصد أعطال Windows وسجلات الأخطاء ذات الصلة",
        },
        {
            "category": "software_and_updates",
            "purpose": "توثيق تغيرات البرامج وتحديثات النظام والتعريفات المؤثرة على الاستقرار",
        },
    ],
    "excludedData": [
        "محتويات الملفات الشخصية للمستخدم",
        "كلمات المرور",
        "الملفات المرفوعة دون وظيفة مستقلة وموافقة صريحة",
    ],
    "retentionPolicy": "تخضع لحسم سياسة الاحتفاظ المعتمدة (انظر Open Question 6)",
}


@router.get("/collection-scope", status_code=status.HTTP_200_OK)
def get_collection_scope(
    _current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict:
    return success_response(COLLECTION_SCOPE_PAYLOAD)


@router.delete("/device-data", status_code=status.HTTP_200_OK)
def delete_device_data(
    payload: DeleteDeviceDataRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: DatabaseClient = Depends(get_db_client),
) -> dict:
    if not payload.confirmDeletion:
        raise AppError(400, "VALIDATION_ERROR", "Explicit deletion confirmation is required.", {"confirmDeletion": "must be true"})
    with db.connection() as conn:
        device = conn.execute("SELECT id FROM devices WHERE user_id = ? AND is_active = ? LIMIT 1", (current_user.user_id, db.bool_val(True))).fetchone()
        if device is None:
            raise AppError(404, "NOT_FOUND", "No linked device.")
        device_id = device["id"]
        # Delete dependent rows in FK-safe order and keep the linked device itself.
        conn.execute("DELETE FROM chat_messages WHERE session_id IN (SELECT id FROM chat_sessions WHERE device_id = ?)", (device_id,))
        conn.execute("DELETE FROM chat_sessions WHERE device_id = ?", (device_id,))
        conn.execute("DELETE FROM repair_executions WHERE device_id = ?", (device_id,))
        conn.execute("DELETE FROM repair_approvals WHERE proposal_id IN (SELECT id FROM repair_proposals WHERE device_id = ?)", (device_id,))
        conn.execute("DELETE FROM repair_proposals WHERE device_id = ?", (device_id,))
        conn.execute("DELETE FROM diagnostic_tasks WHERE device_id = ?", (device_id,))
        conn.execute("DELETE FROM diagnostic_findings WHERE session_id IN (SELECT id FROM diagnostic_sessions WHERE device_id = ?)", (device_id,))
        conn.execute("DELETE FROM diagnostic_sessions WHERE device_id = ?", (device_id,))
        for table in ("notifications", "periodic_reports", "metric_samples", "system_events", "installed_software", "software_updates", "sync_queue"):
            conn.execute(f"DELETE FROM {table} WHERE device_id = ?", (device_id,))
    return success_response({"deleted": True, "deletedAt": to_iso_utc(utc_now())})
