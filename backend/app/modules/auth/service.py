"""Auth business logic covering registration, login, token refresh, logout, and /me."""

from typing import Any

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    create_user_tokens,
    decode_user_jwt,
    hash_password,
    verify_password,
)
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import LoginRequest, RefreshRequest, RegisterRequest
from app.modules.devices.repository import DevicesRepository
from app.modules.devices.service import serialize_device_dto


def serialize_profile(row: dict) -> dict[str, Any]:
    """Convert DB profile row into Profile DTO."""
    return {
        "id": row["id"],
        "email": row["email"],
        "fullName": row["full_name"],
        "createdAt": row["created_at"],
    }


class AuthService:
    """Service layer for authentication and user session management."""

    def __init__(
        self,
        auth_repo: AuthRepository,
        devices_repo: DevicesRepository,
        settings: Settings,
    ) -> None:
        self.auth_repo = auth_repo
        self.devices_repo = devices_repo
        self.settings = settings

    def register(self, payload: RegisterRequest) -> dict[str, Any]:
        """Register a new account and return profile + tokens."""
        existing = self.auth_repo.get_profile_by_email(payload.email)
        if existing is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DUPLICATE",
                "البريد الإلكتروني مسجل مسبقاً.",
            )

        pw_hash = hash_password(payload.password)
        profile = self.auth_repo.create_profile(
            email=payload.email,
            password_hash=pw_hash,
            full_name=payload.fullName,
        )
        tokens = create_user_tokens(profile["id"], profile["email"], self.settings)
        return {
            "user": serialize_profile(profile),
            "linkedDevice": None,
            "accessToken": tokens["access_token"],
            "refreshToken": tokens["refresh_token"],
            "accessTokenExpiresAt": tokens["access_token_expires_at"],
        }

    def login(self, payload: LoginRequest) -> dict[str, Any]:
        """Authenticate credentials and return user, linkedDevice summary, and tokens."""
        profile = self.auth_repo.get_profile_by_email(payload.email)
        if profile is None or not verify_password(payload.password, profile["password_hash"]):
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "AUTH_REQUIRED",
                "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
            )

        active_device = self.devices_repo.get_active_device_by_user(profile["id"])
        tokens = create_user_tokens(profile["id"], profile["email"], self.settings)
        return {
            "user": serialize_profile(profile),
            "linkedDevice": serialize_device_dto(active_device) if active_device else None,
            "accessToken": tokens["access_token"],
            "refreshToken": tokens["refresh_token"],
            "accessTokenExpiresAt": tokens["access_token_expires_at"],
        }

    def refresh(self, payload: RefreshRequest) -> dict[str, Any]:
        """Rotate refreshToken and issue a new short-lived accessToken."""
        decoded = decode_user_jwt(
            payload.refreshToken,
            self.settings,
            expected_type="refresh",
        )
        jti = decoded.get("jti")
        user_id = decoded.get("sub")
        if not jti or not user_id or self.auth_repo.is_token_revoked(jti):
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "TOKEN_INVALID",
                "رمز التجديد منتهي أو مُبطل.",
            )

        profile = self.auth_repo.get_profile_by_id(user_id)
        if profile is None:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "TOKEN_INVALID",
                "المستخدم غير موجود.",
            )

        self.auth_repo.revoke_token_jti(jti)
        tokens = create_user_tokens(profile["id"], profile["email"], self.settings)
        return {
            "accessToken": tokens["access_token"],
            "refreshToken": tokens["refresh_token"],
            "accessTokenExpiresAt": tokens["access_token_expires_at"],
        }

    def logout(self, token_jti: str | None) -> None:
        """Invalidate current access token session."""
        if token_jti:
            self.auth_repo.revoke_token_jti(token_jti)

    def get_me(self, user_id: str) -> dict[str, Any]:
        """Return authenticated user profile and linkedDevice summary."""
        profile = self.auth_repo.get_profile_by_id(user_id)
        if profile is None:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "TOKEN_INVALID",
                "الحساب غير موجود.",
            )
        active_device = self.devices_repo.get_active_device_by_user(user_id)
        return {
            "user": serialize_profile(profile),
            "linkedDevice": serialize_device_dto(active_device) if active_device else None,
        }
