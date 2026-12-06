"""Integration tests for /v1/auth endpoints (P1-TST-01)."""

from fastapi.testclient import TestClient


def test_register_login_refresh_me_and_logout(client: TestClient) -> None:
    # 1. Register
    reg_res = client.post(
        "/v1/auth/register",
        json={
            "email": "User1@Example.com",
            "password": "StrongPassword123",
            "fullName": "أحمد محمد",
        },
    )
    assert reg_res.status_code == 201
    reg_body = reg_res.json()
    assert reg_body["success"] is True
    assert reg_body["error"] is None
    assert reg_body["data"]["user"]["email"] == "user1@example.com"
    assert reg_body["data"]["linkedDevice"] is None
    access_token = reg_body["data"]["accessToken"]
    refresh_token = reg_body["data"]["refreshToken"]

    # 2. Duplicate registration rejected with 409 DUPLICATE
    dup_res = client.post(
        "/v1/auth/register",
        json={
            "email": "user1@example.com",
            "password": "StrongPassword123",
        },
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "DUPLICATE"

    # 3. Invalid login rejected with 401 AUTH_REQUIRED
    bad_login = client.post(
        "/v1/auth/login",
        json={"email": "user1@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "AUTH_REQUIRED"

    # 4. Valid login returns 200
    login_res = client.post(
        "/v1/auth/login",
        json={"email": "user1@example.com", "password": "StrongPassword123"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["data"]["user"]["email"] == "user1@example.com"

    # 5. /auth/me works with Bearer token
    me_res = client.get(
        "/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["data"]["linkedDevice"] is None

    # 6. Refresh rotates token and rejects reused old refresh token
    ref_res = client.post("/v1/auth/refresh", json={"refreshToken": refresh_token})
    assert ref_res.status_code == 200
    new_access = ref_res.json()["data"]["accessToken"]
    assert new_access != access_token

    reused_ref = client.post("/v1/auth/refresh", json={"refreshToken": refresh_token})
    assert reused_ref.status_code == 401
    assert reused_ref.json()["error"]["code"] == "TOKEN_INVALID"

    # 7. Logout returns 204 and revokes that access token
    logout_res = client.post(
        "/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout_res.status_code == 204

    after_logout = client.get(
        "/v1/auth/me",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert after_logout.status_code == 401
    assert after_logout.json()["error"]["code"] == "TOKEN_INVALID"


def test_register_validation_error_returns_standard_envelope(client: TestClient) -> None:
    res = client.post(
        "/v1/auth/register",
        json={"email": "not-an-email", "password": "123"},
    )
    assert res.status_code == 400
    body = res.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "fields" in body["error"]
