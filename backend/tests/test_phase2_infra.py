"""Phase 2 infrastructure & DB adapter tests (P2-INF-01, P2-BE-01)."""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, PostgresConnectionWrapper
from app.main import create_app
from app.modules.telemetry.router import enforce_sync_payload_limit, get_telemetry_service


# ------------------------------------------------------- P2-BE-01: DB adapter
def test_postgres_mode_used_for_real_supabase_url() -> None:
    url = "postgresql://app_user:secret@db.jbcweihxxonuurhhiloz.supabase.co:5432/postgres"
    assert DatabaseClient._should_use_postgres(url) is True


def test_sqlite_mode_used_for_local_and_test() -> None:
    assert DatabaseClient._should_use_postgres("sqlite:///:memory:") is False
    assert DatabaseClient._should_use_postgres("sqlite:///./backend_local.db") is False


def test_local_supabase_and_placeholders_stay_on_sqlite() -> None:
    # Local Supabase stack (auth only, not the telemetry DB target).
    assert (
        DatabaseClient._should_use_postgres(
            "postgresql://postgres:postgres@localhost:54322/postgres"
        )
        is False
    )
    # Unconfigured placeholder URLs never reach a live database.
    assert (
        DatabaseClient._should_use_postgres("postgresql://<user>:<pass>@<project>:5432/db")
        is False
    )


def test_postgres_wrapper_converts_placeholders() -> None:
    class FakeRawConn:
        def __init__(self) -> None:
            self.seen_sql: str = ""
            self.seen_params: tuple = ()

        def execute(self, sql: str, params):  # noqa: ANN001
            self.seen_sql = sql
            self.seen_params = params
            return "ok"

    raw = FakeRawConn()
    wrapper = PostgresConnectionWrapper(raw)
    result = wrapper.execute("SELECT * FROM devices WHERE id = ? AND is_active = ?", ("x", True))
    assert result == "ok"
    assert "?" not in raw.seen_sql
    assert raw.seen_sql.count("%s") == 2
    assert raw.seen_params == ("x", True)


# ---------------------------------------------------- P2-INF-01: size limits
def _make_request(body: bytes) -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "path": "/v1/agent/sync/batch",
        "query_string": b"",
        "headers": [(b"content-length", str(len(body)).encode("ascii"))],
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


# pytest-asyncio is not a dependency: run coroutines via asyncio.run().
def test_sync_payload_over_limit_is_rejected() -> None:
    settings = Settings(APP_ENV="test", SYNC_MAX_BATCH_BYTES=100)

    async def scenario() -> None:
        with pytest.raises(AppError) as exc_info:
            await enforce_sync_payload_limit(_make_request(b"x" * 500), settings)
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "VALIDATION_ERROR"

    asyncio.run(scenario())


def test_sync_payload_within_limit_passes() -> None:
    settings = Settings(APP_ENV="test", SYNC_MAX_BATCH_BYTES=10_000)

    async def scenario() -> None:
        await enforce_sync_payload_limit(_make_request(b'{"batchId": "x"}'), settings)

    asyncio.run(scenario())  # no raise


def test_sync_endpoint_enforces_processing_timeout(client: TestClient) -> None:
    """SYNC_REQUEST_TIMEOUT_SECONDS bounds /agent/sync/batch processing."""
    from tests.test_telemetry_sync import _link_device, _metric, _register_user

    token = _register_user(client, "timeout-owner@example.com")
    device_id, device_token = _link_device(client, token)

    class SlowService:
        def ingest_sync_batch(self, _device_id, _payload):  # noqa: ANN001
            time.sleep(2.0)
            return {}

    app = client.app
    app.dependency_overrides[get_telemetry_service] = lambda: SlowService()

    original_cache = get_settings()
    get_settings.cache_clear()
    import os

    os.environ["SYNC_REQUEST_TIMEOUT_SECONDS"] = "1"
    try:
        started = time.monotonic()
        res = client.post(
            "/v1/agent/sync/batch",
            headers={"Authorization": f"Bearer {device_token}", "X-Device-Id": device_id},
            json={"batchId": "33333333-3333-4333-8333-333333333333", "metricSamples": [_metric()]},
        )
        elapsed = time.monotonic() - started
    finally:
        del os.environ["SYNC_REQUEST_TIMEOUT_SECONDS"]
        get_settings.cache_clear()
        app.dependency_overrides.pop(get_telemetry_service, None)

    assert res.status_code == 500
    assert res.json()["error"]["code"] == "INTERNAL"
    assert elapsed < 2.0  # returned at the timeout, not after the slow work
    assert original_cache is not None
