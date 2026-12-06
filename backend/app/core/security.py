"""Security helpers: JWT tokens, password hashing, linking codes, and device tokens."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import uuid
from typing import Any

import jwt
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError

LINKING_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_iso_utc(dt: datetime | None) -> str | None:
    """Format datetime as ISO 8601 UTC string ending in Z."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso_utc(value: str | datetime) -> datetime:
    """Parse ISO 8601 UTC string (or datetime from Postgres) to aware datetime."""
    if isinstance(value, datetime):
        dt = value
    else:
        normalized = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 for local/dev credential storage."""
    actual_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        actual_salt.encode("utf-8"),
        200_000,
    ).hex()
    return f"pbkdf2_sha256${actual_salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt, expected = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    candidate = hash_password(password, salt=salt).split("$", 2)[2]
    return hmac.compare_digest(candidate, expected)


def hash_secret_token(raw_value: str, secret: str) -> str:
    """Create deterministic HMAC-SHA256 hash for deviceToken or linkingCode."""
    return hmac.new(
        secret.encode("utf-8"),
        raw_value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_linking_code() -> str:
    """Generate short-lived XXXX-XXXX linking code."""
    part1 = "".join(secrets.choice(LINKING_CODE_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(LINKING_CODE_ALPHABET) for _ in range(4))
    return f"{part1}-{part2}"


def generate_device_token() -> str:
    """Generate high-entropy opaque deviceToken prefixed with dev_tok_."""
    return f"dev_tok_{secrets.token_urlsafe(32)}"


def create_user_tokens(
    user_id: str,
    email: str,
    settings: Settings,
) -> dict[str, Any]:
    """Issue short-lived accessToken and refreshToken JWTs."""
    now = utc_now()
    access_exp = now + timedelta(minutes=settings.access_token_ttl_minutes)
    refresh_exp = now + timedelta(days=settings.refresh_token_ttl_days)

    access_payload = {
        "sub": user_id,
        "email": email,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    refresh_payload = {
        "sub": user_id,
        "email": email,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(refresh_exp.timestamp()),
    }

    access_token = jwt.encode(access_payload, settings.jwt_secret, algorithm="HS256")
    refresh_token = jwt.encode(refresh_payload, settings.jwt_secret, algorithm="HS256")
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "access_token_expires_at": to_iso_utc(access_exp),
        "refresh_token_expires_at": to_iso_utc(refresh_exp),
    }


def decode_user_jwt(token: str, settings: Settings, expected_type: str = "access") -> dict[str, Any]:
    """Decode and validate a user JWT, mapping expired/invalid states to API error codes."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        if expected_type == "refresh":
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "TOKEN_INVALID",
                "رمز التجديد منتهي الصلاحية أو مُبطل.",
            ) from exc
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_EXPIRED",
            "انتهت صلاحية رمز الدخول؛ يرجى تجديد الجلسة.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "رمز المصادقة غير صالح.",
        ) from exc

    token_type = payload.get("type")
    if token_type is not None and token_type != expected_type:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "TOKEN_INVALID",
            "نوع رمز المصادقة غير مطابق.",
        )
    return payload
