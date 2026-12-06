"""Integration tests for /v1/devices and /v1/agent/link/complete (P1-TST-01)."""

from fastapi.testclient import TestClient

from app.core.dependencies import get_current_agent
from app.db.client import get_db_client
from app.modules.devices.service import UNLINKED_NOTICE


def _register_user(client: TestClient, email: str) -> str:
    res = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "Password123!"},
    )
    assert res.status_code == 201
    return res.json()["data"]["accessToken"]


def test_device_linking_single_device_os_check_and_revoke(client: TestClient) -> None:
    token = _register_user(client, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Unlinked state returns mandatory verbatim notice
    curr = client.get("/v1/devices/current", headers=headers)
    assert curr.status_code == 200
    assert curr.json()["data"]["hasLinkedDevice"] is False
    assert curr.json()["data"]["unlinkedNotice"] == UNLINKED_NOTICE

    # 2. Privacy collection-scope endpoint available for Screen 2
    scope_res = client.get("/v1/privacy/collection-scope", headers=headers)
    assert scope_res.status_code == 200
    assert len(scope_res.json()["data"]["collectedCategories"]) >= 3

    # 3. Link request requires explicit consent
    no_consent = client.post(
        "/v1/devices/link-requests",
        headers=headers,
        json={"userConsentConfirmed": False},
    )
    assert no_consent.status_code == 400
    assert no_consent.json()["error"]["code"] == "VALIDATION_ERROR"

    # 4. Create valid link request
    req_res = client.post(
        "/v1/devices/link-requests",
        headers=headers,
        json={"userConsentConfirmed": True},
    )
    assert req_res.status_code == 201
    linking_code = req_res.json()["data"]["linkingCode"]

    # 5. Reject non-Windows 11 OS with 422 UNSUPPORTED_OS
    bad_os = client.post(
        "/v1/agent/link/complete",
        json={
            "linkingCode": linking_code,
            "explicitConsentAccepted": True,
            "deviceInfo": {
                "deviceName": "LINUX-BOX",
                "osName": "Ubuntu 24.04",
                "osVersion": "24.04",
                "architecture": "x64",
                "agentVersion": "1.0.0",
            },
        },
    )
    assert bad_os.status_code == 422
    assert bad_os.json()["error"]["code"] == "UNSUPPORTED_OS"

    # 6. Complete linking on Windows 11
    ok_link = client.post(
        "/v1/agent/link/complete",
        json={
            "linkingCode": linking_code,
            "explicitConsentAccepted": True,
            "deviceInfo": {
                "deviceName": "DESKTOP-HOME",
                "osName": "Windows 11",
                "osVersion": "24H2",
                "architecture": "x64",
                "agentVersion": "1.0.0",
            },
        },
    )
    assert ok_link.status_code == 201
    link_data = ok_link.json()["data"]
    device_id = link_data["deviceId"]
    device_token = link_data["deviceToken"]
    assert device_token.startswith("dev_tok_")

    # Verify token_hash is stored, NOT plaintext deviceToken
    db = get_db_client()
    with db.connection() as conn:
        cred = conn.execute(
            "SELECT token_hash FROM device_credentials WHERE device_id = ?",
            (device_id,),
        ).fetchone()
        assert cred is not None
        assert cred["token_hash"] != device_token

    # 7. Second link request blocked by MVP single-device rule (409 DEVICE_LIMIT_REACHED)
    second_req = client.post(
        "/v1/devices/link-requests",
        headers=headers,
        json={"userConsentConfirmed": True},
    )
    assert second_req.status_code == 409
    assert second_req.json()["error"]["code"] == "DEVICE_LIMIT_REACHED"

    # 8. Revoke credentials -> agent credential dependency rejects subsequent calls
    revoke_res = client.post(
        "/v1/devices/current/credentials/revoke",
        headers=headers,
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["data"]["credentialsRevoked"] is True

    # Verify get_current_agent rejects revoked credential
    from app.core.config import get_settings
    import pytest
    from app.core.exceptions import AppError

    with pytest.raises(AppError) as exc_info:
        get_current_agent(
            authorization=f"Bearer {device_token}",
            x_device_id=device_id,
            settings=get_settings(),
            db=db,
        )
    assert exc_info.value.code == "TOKEN_INVALID"

    # 9. Delete/unlink device returns 204 and restores unlinked state
    del_res = client.delete("/v1/devices/current", headers=headers)
    assert del_res.status_code == 204
    curr_after = client.get("/v1/devices/current", headers=headers)
    assert curr_after.json()["data"]["hasLinkedDevice"] is False
