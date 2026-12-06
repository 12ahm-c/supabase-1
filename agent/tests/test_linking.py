"""Tests for Windows 11 Agent setup_ui linking, DPAPI storage, and log scrubbing."""

from pathlib import Path
import sys
import httpx
import pytest

from config import AgentConfig, configure_agent_logger
from setup_ui.linking import DeviceInfo, LinkingClient, detect_windows_device_info
from setup_ui.app import _code_from_uri
from storage.credentials import CredentialStore, StoredDeviceCredentials


def test_detect_device_info_returns_valid_metadata() -> None:
    info = detect_windows_device_info("1.0.0")
    assert info.deviceName
    assert info.osName
    assert info.agentVersion == "1.0.0"


def test_browser_link_uri_prefills_only_valid_pairing_links() -> None:
    assert _code_from_uri("smartpctechnician://link?code=abcd-1234") == "ABCD-1234"
    assert _code_from_uri("https://example.test/link?code=abcd-1234") is None
    assert _code_from_uri("smartpctechnician://other?code=abcd-1234") is None


def test_setup_bootstrap_requests_install_mode_without_argument_error(monkeypatch) -> None:
    import runpy
    from setup_ui import app

    installed = Path("C:/test/SmartPCTechnicianAgent.exe")
    launched = []
    class NoCredentials:
        def load(self):
            return None

    monkeypatch.setattr(app, "_install_self", lambda: installed)
    monkeypatch.setattr(app, "CredentialStore", NoCredentials)
    monkeypatch.setattr(app.subprocess, "Popen", lambda *args, **kwargs: launched.append((args, kwargs)))
    monkeypatch.setattr(sys, "argv", ["bootstrap.py"])

    runpy.run_module("setup_ui.bootstrap", run_name="__main__")

    assert launched and launched[0][0][0] == [str(installed)]


def test_setup_update_restarts_service_when_credentials_exist(monkeypatch) -> None:
    from setup_ui import app
    import tkinter.messagebox as messagebox

    installed = Path("C:/test/SmartPCTechnicianAgent.exe")
    launched = []
    class ExistingCredentials:
        def load(self):
            return object()

    monkeypatch.setattr(app, "_install_self", lambda: installed)
    monkeypatch.setattr(app, "CredentialStore", ExistingCredentials)
    monkeypatch.setattr(app.subprocess, "Popen", lambda *args, **kwargs: launched.append((args, kwargs)))
    monkeypatch.setattr(messagebox, "showinfo", lambda *args, **kwargs: None)

    app.main(["--install"])

    assert launched and launched[0][0][0] == [str(installed), "--service"]


def test_installer_copies_payload_from_unicode_temp_path(tmp_path: Path) -> None:
    from setup_ui.app import _copy_install_payload

    temp_bundle = tmp_path / "Temp" / "مساعد تنزيل 1"
    temp_bundle.mkdir(parents=True)
    source_exe = temp_bundle / "مساعد.exe"
    config = temp_bundle / "agent-config.json"
    source_exe.write_bytes(b"installer executable")
    config.write_text('{"apiBaseUrl":"https://api.example.test/v1"}', encoding="utf-8")
    install_dir = tmp_path / "LocalAppData" / "Programs" / "SmartPCTechnician"

    installed_exe = _copy_install_payload(source_exe, config, install_dir)

    assert installed_exe.read_bytes() == b"installer executable"
    assert (install_dir / "agent-config.json").read_text(encoding="utf-8").startswith("{")
    assert not (install_dir / "SmartPCTechnicianAgent.exe.new").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI test requires Windows")
def test_dpapi_credential_store_roundtrip(tmp_path: Path) -> None:
    store = CredentialStore(tmp_path / "creds.dpapi")
    creds = StoredDeviceCredentials(
        device_id="dev-123",
        credential_id="cred-456",
        device_token="dev_tok_secret_value",
        token_expires_at="2027-01-01T00:00:00.000Z",
    )
    store.save(creds)

    raw_file = (tmp_path / "creds.dpapi").read_text(encoding="utf-8")
    assert "dev_tok_secret_value" not in raw_file

    loaded = store.load()
    assert loaded == creds

    store.clear()
    assert store.load() is None


def test_linking_client_requires_consent_and_persists_dpapi(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/agent/link/complete"
        return httpx.Response(
            201,
            json={
                "success": True,
                "data": {
                    "deviceId": "11111111-1111-4111-8111-111111111111",
                    "credentialId": "22222222-2222-4222-8222-222222222222",
                    "deviceToken": "dev_tok_abc123",
                    "tokenExpiresAt": "2027-01-01T00:00:00.000Z",
                    "syncConfig": {"notes": "test"},
                },
                "error": None,
                "meta": None,
            },
        )

    cfg = AgentConfig(
        api_base_url="http://localhost:8000/v1",
        agent_version="1.0.0",
        log_dir=tmp_path / "logs",
        log_max_bytes=10240,
        log_backup_count=2,
    )
    store = CredentialStore(tmp_path / "creds.dpapi")
    client = LinkingClient(
        config=cfg,
        credential_store=store,
        transport=httpx.MockTransport(handler),
    )

    info = DeviceInfo("DESKTOP-TEST", "Windows 11", "Build 26100", "x64", "1.0.0")
    with pytest.raises(ValueError):
        client.complete_link("ABCD-1234", explicit_consent_accepted=False, device_info=info)

    creds = client.complete_link("abcd-1234", explicit_consent_accepted=True, device_info=info)
    assert creds.device_token == "dev_tok_abc123"
    assert store.load() == creds


def test_agent_logger_scrubs_secrets(tmp_path: Path) -> None:
    cfg = AgentConfig(
        api_base_url="http://localhost:8000/v1",
        agent_version="1.0.0",
        log_dir=tmp_path / "scrub_logs",
        log_max_bytes=10240,
        log_backup_count=1,
    )
    logger = configure_agent_logger(cfg)
    logger.info("Attempted link with code ABCD-5678 and token dev_tok_supersecret")
    for h in logger.handlers:
        h.flush()
    log_text = (cfg.log_dir / "agent.log").read_text(encoding="utf-8")
    assert "ABCD-5678" not in log_text
    assert "dev_tok_supersecret" not in log_text
    assert "[REDACTED]" in log_text
