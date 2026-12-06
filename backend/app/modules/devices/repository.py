"""Repository for devices, device_link_requests, and device_credentials."""

import sqlite3
import uuid

from app.core.security import to_iso_utc, utc_now
from app.db.base_repository import BaseRepository


class DevicesRepository(BaseRepository):
    """Persistence operations enforcing device ownership and single-device limits."""

    def get_active_device_by_user(self, user_id: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM devices
                WHERE user_id = ? AND is_active = ?
                LIMIT 1
                """,
                (user_id, self.db.bool_val(True)),
            ).fetchone()
        return dict(row) if row is not None else None

    def create_link_request(
        self,
        user_id: str,
        code_hash: str,
        consent_confirmed: bool,
        expires_at: str,
    ) -> dict:
        request_id = str(uuid.uuid4())
        created_at = to_iso_utc(utc_now())
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO device_link_requests
                    (id, user_id, code_hash, consent_confirmed, expires_at, consumed_at, created_at)
                VALUES (?, ?, ?, ?, ?, NULL, ?)
                """,
                (
                    request_id,
                    user_id,
                    code_hash,
                    self.db.bool_val(consent_confirmed),
                    expires_at,
                    created_at,
                ),
            )
        return {
            "id": request_id,
            "user_id": user_id,
            "code_hash": code_hash,
            "consent_confirmed": consent_confirmed,
            "expires_at": expires_at,
            "consumed_at": None,
            "created_at": created_at,
        }

    def get_link_request_by_code_hash(self, code_hash: str) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM device_link_requests
                WHERE code_hash = ?
                LIMIT 1
                """,
                (code_hash,),
            ).fetchone()
        return dict(row) if row is not None else None

    def complete_device_link(
        self,
        link_request_id: str,
        user_id: str,
        device_info: dict,
        token_hash: str,
        token_expires_at: str,
    ) -> tuple[dict, dict]:
        """Atomically consume link request, create device, and issue credential."""
        now_iso = to_iso_utc(utc_now())
        device_id = str(uuid.uuid4())
        credential_id = str(uuid.uuid4())

        with self.db.connection() as conn:
            updated = conn.execute(
                """
                UPDATE device_link_requests
                SET consumed_at = ?
                WHERE id = ? AND consumed_at IS NULL
                """,
                (now_iso, link_request_id),
            )
            if updated.rowcount == 0:
                raise ValueError("LINK_REQUEST_ALREADY_CONSUMED")

            try:
                conn.execute(
                    """
                    INSERT INTO devices
                        (id, user_id, device_name, os_name, os_version, architecture,
                         agent_version, is_active, last_seen_at, last_sync_at, linked_at, unlinked_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL)
                    """,
                    (
                        device_id,
                        user_id,
                        device_info["deviceName"],
                        device_info["osName"],
                        device_info["osVersion"],
                        device_info["architecture"],
                        device_info["agentVersion"],
                        self.db.bool_val(True),
                        now_iso,
                    ),
                )
            except Exception as exc:
                if isinstance(exc, sqlite3.IntegrityError) or "unique" in str(exc).lower():
                    raise ValueError("DEVICE_LIMIT_REACHED") from exc
                raise

            conn.execute(
                """
                INSERT INTO device_credentials
                    (id, device_id, token_hash, issued_at, expires_at, revoked_at)
                VALUES (?, ?, ?, ?, ?, NULL)
                """,
                (credential_id, device_id, token_hash, now_iso, token_expires_at),
            )

        device = {
            "id": device_id,
            "user_id": user_id,
            "device_name": device_info["deviceName"],
            "os_name": device_info["osName"],
            "os_version": device_info["osVersion"],
            "architecture": device_info["architecture"],
            "agent_version": device_info["agentVersion"],
            "is_active": self.db.bool_val(True),
            "last_seen_at": None,
            "last_sync_at": None,
            "linked_at": now_iso,
            "unlinked_at": None,
        }
        credential = {
            "id": credential_id,
            "device_id": device_id,
            "issued_at": now_iso,
            "expires_at": token_expires_at,
        }
        return device, credential

    def revoke_active_credentials(self, device_id: str) -> str:
        revoked_at = to_iso_utc(utc_now())
        with self.db.connection() as conn:
            conn.execute(
                """
                UPDATE device_credentials
                SET revoked_at = ?
                WHERE device_id = ? AND revoked_at IS NULL
                """,
                (revoked_at, device_id),
            )
        return revoked_at

    @staticmethod
    def _purge_device_rows(conn, device_id: str) -> None:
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

    def unlink_device(self, device_id: str, user_id: str, delete_device_data: bool = False) -> bool:
        now_iso = to_iso_utc(utc_now())
        with self.db.connection() as conn:
            if delete_device_data:
                self._purge_device_rows(conn, device_id)
            cursor = conn.execute(
                """
                UPDATE devices
                SET is_active = ?, unlinked_at = ?
                WHERE id = ? AND user_id = ? AND is_active = ?
                """,
                (self.db.bool_val(False), now_iso, device_id, user_id, self.db.bool_val(True)),
            )
            conn.execute(
                """
                UPDATE device_credentials
                SET revoked_at = COALESCE(revoked_at, ?)
                WHERE device_id = ?
                """,
                (now_iso, device_id),
            )
        return cursor.rowcount > 0

    def purge_device_data(self, device_id: str) -> None:
        """Delete telemetry and dependent user data while retaining the device row."""
        with self.db.connection() as conn:
            self._purge_device_rows(conn, device_id)
