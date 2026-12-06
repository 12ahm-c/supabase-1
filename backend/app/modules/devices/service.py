"""Devices & linking business logic enforcing MVP single-Windows-11-PC rules."""

from datetime import timedelta
from typing import Any

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    generate_device_token,
    generate_linking_code,
    hash_secret_token,
    parse_iso_utc,
    to_iso_utc,
    utc_now,
)
from app.modules.devices.repository import DevicesRepository
from app.modules.devices.schemas import AgentLinkCompleteRequest, LinkRequestCreate

UNLINKED_NOTICE = (
    "لم تربط حاسوبك بعد. افتح التطبيق من حاسوب Windows وثبّت مساعد الفني الذكي لبدء استخدام خدمات التشخيص"
)

DATA_COLLECTION_SUMMARY = [
    "قياسات الأداء الدورية (CPU، RAM، التخزين، البطارية، الحرارة عند توفرها)",
    "أحداث Windows وسجلات الأخطاء ذات الصلة",
    "البرامج المثبتة أو المحذوفة وتحديثات النظام والتعريفات ضمن النطاق المعتمد",
]


def serialize_device_dto(device: dict, settings: Settings | None = None) -> dict[str, Any]:
    """Convert devices DB row into Device / DeviceSummary DTO."""
    # Connection state is offline until a heartbeat has been received.
    if not device.get("last_seen_at"):
        connection_state = "offline"
    elif settings is None or settings.device_stale_after_seconds is None or settings.device_offline_after_seconds is None:
        connection_state = "stale"
    else:
        age = max(0, (utc_now() - parse_iso_utc(device["last_seen_at"])).total_seconds())
        connection_state = "offline" if age >= settings.device_offline_after_seconds else "stale" if age >= settings.device_stale_after_seconds else "online"
    return {
        "id": device["id"],
        "userId": device["user_id"],
        "deviceName": device["device_name"],
        "osName": device["os_name"],
        "osVersion": device["os_version"],
        "architecture": device["architecture"],
        "agentVersion": device["agent_version"],
            "connectionState": connection_state,
        "lastSeenAt": device.get("last_seen_at"),
        "lastSyncAt": device.get("last_sync_at"),
        "linkedAt": device["linked_at"],
    }


class DevicesService:
    """Service layer for device linking, single-device enforcement, and credential revocation."""

    def __init__(self, repo: DevicesRepository, settings: Settings) -> None:
        self.repo = repo
        self.settings = settings

    def get_current_device(self, user_id: str) -> dict[str, Any]:
        """Return current linked device or mandatory unlinkedNotice."""
        device = self.repo.get_active_device_by_user(user_id)
        if device is None:
            return {
                "hasLinkedDevice": False,
                "device": None,
                "unlinkedNotice": UNLINKED_NOTICE,
            }
        return {
            "hasLinkedDevice": True,
            "device": serialize_device_dto(device, self.settings),
            "unlinkedNotice": None,
        }

    def create_link_request(self, user_id: str, payload: LinkRequestCreate) -> dict[str, Any]:
        """Create a short-lived linking code after explicit web consent."""
        if payload.userConsentConfirmed is not True:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "يجب تأكيد الموافقة الصريحة قبل إنشاء رمز الربط.",
                fields={"userConsentConfirmed": "يجب أن تكون القيمة true"},
            )

        existing = self.repo.get_active_device_by_user(user_id)
        if existing is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DEVICE_LIMIT_REACHED",
                "الحساب مرتبط مسبقاً بحاسوب نشط؛ حد الإصدار الأول هو جهاز واحد فقط.",
            )

        linking_code = generate_linking_code()
        code_hash = hash_secret_token(linking_code, self.settings.device_token_signing_secret)
        expires_at = to_iso_utc(
            utc_now() + timedelta(minutes=self.settings.linking_code_ttl_minutes)
        )
        assert expires_at is not None

        self.repo.create_link_request(
            user_id=user_id,
            code_hash=code_hash,
            consent_confirmed=True,
            expires_at=expires_at,
        )
        return {
            "linkingCode": linking_code,
            "expiresAt": expires_at,
            "dataCollectionSummary": DATA_COLLECTION_SUMMARY,
        }

    def complete_agent_link(self, payload: AgentLinkCompleteRequest) -> dict[str, Any]:
        """Complete Windows 11 Agent linking and issue one-time deviceToken."""
        if payload.explicitConsentAccepted is not True:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "يجب قبول الموافقة الصريحة في واجهة Agent لإتمام الربط.",
                fields={"explicitConsentAccepted": "يجب أن تكون القيمة true"},
            )

        normalized_code = payload.linkingCode.strip().upper()
        code_hash = hash_secret_token(normalized_code, self.settings.device_token_signing_secret)
        link_request = self.repo.get_link_request_by_code_hash(code_hash)
        if link_request is None:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "رمز الربط غير صالح.",
                fields={"linkingCode": "رمز الربط غير صحيح"},
            )

        if link_request["consumed_at"] is not None:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "تم استخدام رمز الربط مسبقاً.",
                fields={"linkingCode": "تم استهلاك هذا الرمز"},
            )

        if parse_iso_utc(link_request["expires_at"]) <= utc_now():
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "انتهت صلاحية رمز الربط.",
                fields={"linkingCode": "الرمز منتهي الصلاحية"},
            )

        if payload.deviceInfo.osName.strip() != "Windows 11":
            raise AppError(
                422,
                "UNSUPPORTED_OS",
                "نظام التشغيل غير مدعوم في الإصدار الأول؛ يتطلب Windows 11 فقط.",
            )

        existing = self.repo.get_active_device_by_user(link_request["user_id"])
        if existing is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DEVICE_LIMIT_REACHED",
                "يوجد جهاز مرتبط مسبقاً لهذا الحساب.",
            )

        device_token = generate_device_token()
        token_hash = hash_secret_token(device_token, self.settings.device_token_signing_secret)
        token_expires_at = to_iso_utc(
            utc_now() + timedelta(days=self.settings.device_token_ttl_days)
        )
        assert token_expires_at is not None

        try:
            device, credential = self.repo.complete_device_link(
                link_request_id=link_request["id"],
                user_id=link_request["user_id"],
                device_info=payload.deviceInfo.model_dump(),
                token_hash=token_hash,
                token_expires_at=token_expires_at,
            )
        except ValueError as exc:
            if str(exc) == "DEVICE_LIMIT_REACHED":
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "DEVICE_LIMIT_REACHED",
                    "يوجد جهاز مرتبط مسبقاً لهذا الحساب.",
                ) from exc
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "VALIDATION_ERROR",
                "تعذر إتمام الربط باستخدام رمز مستهلك.",
            ) from exc

        return {
            "deviceId": device["id"],
            "credentialId": credential["id"],
            "deviceToken": device_token,
            "tokenExpiresAt": token_expires_at,
            "syncConfig": {
                "notes": "تُضبط فترات القياس وفق القيم المعتمدة في الخادم عند توفرها (انظر Open Question 2)"
            },
        }

    def revoke_credentials(self, user_id: str) -> dict[str, Any]:
        """Immediately revoke active device_credentials without unlinking device."""
        device = self.repo.get_active_device_by_user(user_id)
        if device is None:
            raise AppError(
                status.HTTP_404_NOT_FOUND,
                "NOT_FOUND",
                "لا يوجد جهاز مرتبط بالحساب.",
            )

        revoked_at = self.repo.revoke_active_credentials(device["id"])
        return {
            "deviceId": device["id"],
            "credentialsRevoked": True,
            "revokedAt": revoked_at,
        }

    def delete_current_device(self, user_id: str, delete_device_data: bool = False) -> None:
        """Unlink active device and revoke credentials."""
        device = self.repo.get_active_device_by_user(user_id)
        if device is None:
            raise AppError(
                status.HTTP_404_NOT_FOUND,
                "NOT_FOUND",
                "لا يوجد جهاز مرتبط بالحساب.",
            )
        self.repo.unlink_device(device["id"], user_id, delete_device_data=delete_device_data)
