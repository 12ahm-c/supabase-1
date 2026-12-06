"""FastAPI dependency injection for user authentication, agent auth, and ownership checks."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decode_user_jwt, hash_secret_token, parse_iso_utc, utc_now
from app.db.client import DatabaseClient, get_db_client


@dataclass(frozen=True)
class AuthenticatedUser:
    """Authenticated web user identity extracted from validated JWT."""

    user_id: str
    email: str
    token_jti: str | None = None


@dataclass(frozen=True)
class AuthenticatedAgent:
    """Authenticated Windows 11 Agent device context."""

    device_id: str
    user_id: str
    credential_id: str


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "AUTH_REQUIRED",
            "رمز المصادقة مفقود.",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "صيغة ترويسة المصادقة غير صالحة.",
        )
    return parts[1].strip()


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),
    db: DatabaseClient = Depends(get_db_client),
) -> AuthenticatedUser:
    """Validate User Bearer JWT and ensure session is not revoked."""
    token = _extract_bearer_token(authorization)
    payload = decode_user_jwt(token, settings, expected_type="access")
    jti = payload.get("jti")
    if jti:
        with db.connection() as conn:
            revoked = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?",
                (jti,),
            ).fetchone()
            if revoked is not None:
                raise AppError(
                    status.HTTP_401_UNAUTHORIZED,
                    "TOKEN_INVALID",
                    "تم إنهاء هذه الجلسة مسبقاً.",
                )

    user_id = payload.get("sub")
    email = payload.get("email", "")
    if not user_id:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "رمز المصادقة لا يحتوي على هوية صالحة.",
        )

    with db.connection() as conn:
        profile = conn.execute(
            "SELECT id, email FROM profiles WHERE id = ?",
            (user_id,),
        ).fetchone()
        if profile is None:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "TOKEN_INVALID",
                "حساب المستخدم غير موجود.",
            )
        email = profile["email"]

    return AuthenticatedUser(user_id=user_id, email=email, token_jti=jti)


def get_current_agent(
    authorization: Annotated[str | None, Header()] = None,
    x_device_id: Annotated[str | None, Header(alias="X-Device-Id")] = None,
    settings: Settings = Depends(get_settings),
    db: DatabaseClient = Depends(get_db_client),
) -> AuthenticatedAgent:
    """Validate Agent Bearer deviceToken + X-Device-Id against active device_credentials."""
    token = _extract_bearer_token(authorization)
    if not x_device_id or not x_device_id.strip():
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "AUTH_REQUIRED",
            "معرف الجهاز X-Device-Id مفقود.",
        )

    token_hash = hash_secret_token(token, settings.device_token_signing_secret)
    with db.connection() as conn:
        row = conn.execute(
            """
            SELECT dc.id AS credential_id, dc.device_id, dc.expires_at, dc.revoked_at,
                   d.user_id, d.is_active
            FROM device_credentials dc
            JOIN devices d ON d.id = dc.device_id
            WHERE dc.device_id = ? AND dc.token_hash = ?
            """,
            (x_device_id.strip(), token_hash),
        ).fetchone()

    if row is None or row["revoked_at"] is not None or not row["is_active"]:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "اعتماد الجهاز غير صالح أو تم إبطاله.",
        )

    if parse_iso_utc(row["expires_at"]) <= utc_now():
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "انتهت صلاحية اعتماد الجهاز.",
        )

    return AuthenticatedAgent(
        device_id=row["device_id"],
        user_id=row["user_id"],
        credential_id=row["credential_id"],
    )


def get_owned_device(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: DatabaseClient = Depends(get_db_client),
) -> dict:
    """Return the user's active device or raise 404 NOT_FOUND."""
    with db.connection() as conn:
        device = conn.execute(
            "SELECT * FROM devices WHERE user_id = ? AND is_active = ?",
            (current_user.user_id, db.bool_val(True)),
        ).fetchone()
    if device is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            "NOT_FOUND",
            "لا يوجد حاسوب مرتبط بالحساب.",
        )
    return dict(device)
