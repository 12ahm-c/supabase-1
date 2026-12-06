"""Cross-user isolation tests and SQL migration RLS verification (P1-DB-03 & P1-TST-01)."""

from pathlib import Path
from fastapi.testclient import TestClient


def test_cross_user_isolation(client: TestClient) -> None:
    user_a = client.post(
        "/v1/auth/register",
        json={"email": "usera@example.com", "password": "Password123!"},
    ).json()["data"]["accessToken"]
    user_b = client.post(
        "/v1/auth/register",
        json={"email": "userb@example.com", "password": "Password123!"},
    ).json()["data"]["accessToken"]

    headers_a = {"Authorization": f"Bearer {user_a}"}
    headers_b = {"Authorization": f"Bearer {user_b}"}

    # User A links a device
    code_a = client.post(
        "/v1/devices/link-requests",
        headers=headers_a,
        json={"userConsentConfirmed": True},
    ).json()["data"]["linkingCode"]

    link_a = client.post(
        "/v1/agent/link/complete",
        json={
            "linkingCode": code_a,
            "explicitConsentAccepted": True,
            "deviceInfo": {
                "deviceName": "PC-USER-A",
                "osName": "Windows 11",
                "osVersion": "24H2",
                "architecture": "x64",
                "agentVersion": "1.0.0",
            },
        },
    )
    assert link_a.status_code == 201

    # User B sees NO linked device and cannot revoke or delete User A's device
    curr_b = client.get("/v1/devices/current", headers=headers_b)
    assert curr_b.status_code == 200
    assert curr_b.json()["data"]["hasLinkedDevice"] is False

    revoke_b = client.post("/v1/devices/current/credentials/revoke", headers=headers_b)
    assert revoke_b.status_code == 404
    assert revoke_b.json()["error"]["code"] == "NOT_FOUND"

    delete_b = client.delete("/v1/devices/current", headers=headers_b)
    assert delete_b.status_code == 404
    assert delete_b.json()["error"]["code"] == "NOT_FOUND"


def test_supabase_migration_contains_all_20_tables_indexes_and_rls() -> None:
    sql_path = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "202612040001_initial_schema.sql"
    )
    sql = sql_path.read_text(encoding="utf-8")

    expected_tables = [
        "profiles",
        "devices",
        "device_credentials",
        "device_link_requests",
        "metric_samples",
        "system_events",
        "installed_software",
        "software_updates",
        "knowledge_articles",
        "diagnostic_sessions",
        "diagnostic_tasks",
        "diagnostic_findings",
        "repair_proposals",
        "repair_approvals",
        "repair_executions",
        "notifications",
        "periodic_reports",
        "sync_queue",
        "chat_sessions",
        "chat_messages",
    ]
    for table in expected_tables:
        assert f"CREATE TABLE IF NOT EXISTS public.{table}" in sql
        assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in sql

    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_devices_active_user" in sql
    assert "WHERE is_active = true;" in sql
    assert "issued_at TIMESTAMPTZ NOT NULL" in sql
    assert "verified_at TIMESTAMPTZ" in sql
