"""Secure Windows 11 credential storage using Windows DPAPI (CryptProtectData)."""

import base64
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys


@dataclass(frozen=True)
class StoredDeviceCredentials:
    """Device credentials persisted locally on Windows 11 (never user password)."""

    device_id: str
    credential_id: str
    device_token: str
    token_expires_at: str


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(raw_bytes: bytes) -> bytes:
    """Encrypt bytes using Windows DPAPI CryptProtectData (current user scope)."""
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI is only available on Windows.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buffer = ctypes.create_string_buffer(raw_bytes, len(raw_bytes))
    in_blob = _DATA_BLOB(len(raw_bytes), in_buffer)
    out_blob = _DATA_BLOB()

    success = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "SmartPCTechnicianDeviceToken",
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    )
    if not success:
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(encrypted_bytes: bytes) -> bytes:
    """Decrypt bytes protected with Windows DPAPI CryptUnprotectData."""
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI is only available on Windows.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buffer = ctypes.create_string_buffer(encrypted_bytes, len(encrypted_bytes))
    in_blob = _DATA_BLOB(len(encrypted_bytes), in_buffer)
    out_blob = _DATA_BLOB()

    success = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    )
    if not success:
        raise ctypes.WinError()

    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class CredentialStore:
    """Persist device credentials protected via Windows DPAPI on disk."""

    def __init__(self, store_path: Path | None = None) -> None:
        if store_path is None:
            local_app_data = os.environ.get("LOCALAPPDATA") or str(
                Path.home() / ".smart_pc_technician"
            )
            store_path = Path(local_app_data) / "SmartPCTechnician" / "credentials.dpapi"
        self.store_path = store_path

    def save(self, creds: StoredDeviceCredentials) -> None:
        """Encrypt and save device credentials (never stores user passwords)."""
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "deviceId": creds.device_id,
                "credentialId": creds.credential_id,
                "deviceToken": creds.device_token,
                "tokenExpiresAt": creds.token_expires_at,
            }
        ).encode("utf-8")
        encrypted = _dpapi_protect(payload)
        encoded = base64.b64encode(encrypted).decode("ascii")
        self.store_path.write_text(encoded, encoding="utf-8")

    def load(self) -> StoredDeviceCredentials | None:
        """Load and decrypt stored device credentials."""
        if not self.store_path.exists():
            return None
        encoded = self.store_path.read_text(encoding="utf-8").strip()
        if not encoded:
            return None
        encrypted = base64.b64decode(encoded.encode("ascii"))
        decrypted = _dpapi_unprotect(encrypted)
        data = json.loads(decrypted.decode("utf-8"))
        return StoredDeviceCredentials(
            device_id=data["deviceId"],
            credential_id=data["credentialId"],
            device_token=data["deviceToken"],
            token_expires_at=data["tokenExpiresAt"],
        )

    def clear(self) -> None:
        """Remove stored device credentials on unlink/revocation."""
        if self.store_path.exists():
            self.store_path.unlink()
