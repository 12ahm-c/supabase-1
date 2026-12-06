"""Windows 11 system detection and initial setup/linking logic (Phase 1)."""

from dataclasses import dataclass
import platform
import socket
import sys
from typing import Any

import httpx

from config import AgentConfig, configure_agent_logger
from storage.credentials import CredentialStore, StoredDeviceCredentials

DATA_COLLECTION_DISCLOSURE = [
    "قياسات الأداء الدورية (CPU، RAM، التخزين، البطارية، الحرارة عند توفرها)",
    "أحداث Windows وسجلات الأخطاء ذات الصلة",
    "البرامج المثبتة أو المحذوفة وتحديثات النظام والتعريفات ضمن النطاق المعتمد",
]


@dataclass(frozen=True)
class DeviceInfo:
    """Host metadata sent to POST /agent/link/complete."""

    deviceName: str
    osName: str
    osVersion: str
    architecture: str
    agentVersion: str

    def to_dict(self) -> dict[str, str]:
        return {
            "deviceName": self.deviceName,
            "osName": self.osName,
            "osVersion": self.osVersion,
            "architecture": self.architecture,
            "agentVersion": self.agentVersion,
        }


def detect_windows_device_info(agent_version: str = "1.0.0") -> DeviceInfo:
    """Collect non-sensitive local device identity for Windows 11 check."""
    sys_name = platform.system()
    os_name = sys_name
    os_version = platform.version()

    if sys_name == "Windows":
        # Windows 11 build numbers start at 22000
        try:
            win_ver = sys.getwindowsversion()
            build = win_ver.build
            os_name = "Windows 11" if build >= 22000 else f"Windows ({win_ver.major}.{win_ver.minor})"
            os_version = f"Build {build}"
        except Exception:
            os_name = "Windows"

    arch_raw = platform.machine().lower()
    arch = "x64" if arch_raw in ("amd64", "x86_64") else (arch_raw or "unknown")
    return DeviceInfo(
        deviceName=socket.gethostname(),
        osName=os_name,
        osVersion=os_version,
        architecture=arch,
        agentVersion=agent_version,
    )


class LinkingClient:
    """Handles initial explicit-consent device linking against FastAPI Backend."""

    def __init__(
        self,
        config: AgentConfig | None = None,
        credential_store: CredentialStore | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config or AgentConfig.from_env()
        self.credential_store = credential_store or CredentialStore()
        self.transport = transport
        self.logger = configure_agent_logger(self.config)

    def complete_link(
        self,
        linking_code: str,
        explicit_consent_accepted: bool,
        device_info: DeviceInfo | None = None,
    ) -> StoredDeviceCredentials:
        """Validate consent, call POST /v1/agent/link/complete, and store deviceToken via DPAPI."""
        if not explicit_consent_accepted:
            raise ValueError("يجب قبول الموافقة الصريحة قبل ربط الجهاز.")

        clean_code = linking_code.strip().upper()
        if not clean_code:
            raise ValueError("يرجى إدخال رمز الربط.")

        info = device_info or detect_windows_device_info(self.config.agent_version)
        payload: dict[str, Any] = {
            "linkingCode": clean_code,
            "explicitConsentAccepted": True,
            "deviceInfo": info.to_dict(),
        }

        with httpx.Client(
            base_url=self.config.api_base_url,
            timeout=15.0,
            transport=self.transport,
        ) as client:
            response = client.post("/agent/link/complete", json=payload)

        body = response.json()
        if response.status_code != 201 or not body.get("success"):
            err = body.get("error") or {}
            code = err.get("code", "UNKNOWN")
            msg = err.get("message", "تعذر إتمام ربط الجهاز.")
            self.logger.warning("Device link failed with code=%s status=%s", code, response.status_code)
            raise RuntimeError(f"[{code}] {msg}")

        data = body["data"]
        creds = StoredDeviceCredentials(
            device_id=data["deviceId"],
            credential_id=data["credentialId"],
            device_token=data["deviceToken"],
            token_expires_at=data["tokenExpiresAt"],
        )
        self.credential_store.save(creds)
        self.logger.info("Device linked successfully deviceId=%s", creds.device_id)
        return creds
