"""Repository for user profiles and token revocation."""

import uuid

from app.core.security import to_iso_utc, utc_now
from app.db.base_repository import BaseRepository


class AuthRepository(BaseRepository):
    """Persistence queries for profiles and revoked tokens."""

    def get_profile_by_email(self, email: str) -> dict | None:
        normalized = email.strip().lower()
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE lower(email) = ?",
                (normalized,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_profile_by_id(self, user_id: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE id = ?",
                (user_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def create_profile(
        self,
        email: str,
        password_hash: str,
        full_name: str | None,
    ) -> dict:
        user_id = str(uuid.uuid4())
        created_at = to_iso_utc(utc_now())
        normalized_email = email.strip().lower()
        clean_name = full_name.strip() if full_name else None
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO profiles (id, email, password_hash, full_name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, normalized_email, password_hash, clean_name, created_at),
            )
        return {
            "id": user_id,
            "email": normalized_email,
            "password_hash": password_hash,
            "full_name": clean_name,
            "created_at": created_at,
        }

    def revoke_token_jti(self, jti: str) -> None:
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO revoked_tokens (jti, revoked_at)
                VALUES (?, ?)
                ON CONFLICT (jti) DO NOTHING
                """,
                (jti, to_iso_utc(utc_now())),
            )

    def is_token_revoked(self, jti: str) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?",
                (jti,),
            ).fetchone()
        return row is not None
