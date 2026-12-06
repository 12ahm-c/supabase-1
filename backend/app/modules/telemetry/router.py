"""FastAPI router for /v1/agent/heartbeat and /v1/agent/sync/batch."""

import asyncio
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.dependencies import AuthenticatedAgent, AuthenticatedUser, get_current_agent, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, get_db_client
from app.modules.telemetry.repository import TelemetryRepository
from app.modules.telemetry.schemas import HeartbeatRequest, SyncBatchRequest
from app.modules.telemetry.service import TelemetryService
from app.modules.telemetry.web_repository import TelemetryWebRepository
from app.modules.telemetry.web_service import TelemetryWebService

router = APIRouter(prefix="/agent", tags=["Agent Telemetry & Sync"])
web_router = APIRouter(tags=["Dashboard & Metrics"])


def get_telemetry_web_service(db: DatabaseClient = Depends(get_db_client)) -> TelemetryWebService:
    return TelemetryWebService(TelemetryWebRepository(db))


@web_router.get("/dashboard")
def dashboard(user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: TelemetryWebService = Depends(get_telemetry_web_service)) -> dict:
    return success_response(service.dashboard(user.user_id))


@web_router.get("/metrics/latest")
def latest_metrics(user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: TelemetryWebService = Depends(get_telemetry_web_service)) -> dict:
    return success_response(service.latest(user.user_id))


@web_router.get("/metrics/history")
def metrics_history(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    service: TelemetryWebService = Depends(get_telemetry_web_service),
) -> dict:
    parsed_values = []
    for value in (from_, to):
        if value:
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    raise ValueError("timezone required")
                parsed_values.append(parsed)
            except ValueError:
                raise AppError(400, "VALIDATION_ERROR", "Invalid timestamp filter.") from None
        else:
            parsed_values.append(None)
    if parsed_values[0] and parsed_values[1] and parsed_values[0] > parsed_values[1]:
        raise AppError(400, "VALIDATION_ERROR", "from must be earlier than to.")
    data, meta = service.history(user.user_id, from_, to, page, limit)
    return {"success": True, "data": data, "error": None, "meta": meta}


def get_telemetry_service(
    db: DatabaseClient = Depends(get_db_client),
) -> TelemetryService:
    """Build TelemetryService instance."""
    return TelemetryService(TelemetryRepository(db))


async def enforce_sync_payload_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce maximum batch payload size on /agent/sync/batch (P2-INF-01)."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.sync_max_batch_bytes:
                raise AppError(
                    status.HTTP_400_BAD_REQUEST,
                    "VALIDATION_ERROR",
                    "حجم دفعة المزامنة يتجاوز الحد المسموح به.",
                    fields={"batch": "payload exceeds maximum allowed bytes"},
                )
        except ValueError:
            pass
    body = await request.body()
    if len(body) > settings.sync_max_batch_bytes:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "VALIDATION_ERROR",
            "حجم دفعة المزامنة يتجاوز الحد المسموح به.",
            fields={"batch": "payload exceeds maximum allowed bytes"},
        )


@router.post("/heartbeat", status_code=status.HTTP_200_OK)
def agent_heartbeat(
    payload: HeartbeatRequest,
    agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)],
    service: TelemetryService = Depends(get_telemetry_service),
) -> dict:
    return success_response(service.record_heartbeat(agent.device_id, payload))


@router.post(
    "/sync/batch",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_sync_payload_limit)],
)
async def agent_sync_batch(
    payload: SyncBatchRequest,
    agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)],
    service: TelemetryService = Depends(get_telemetry_service),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Ingest one telemetry batch with a hard processing deadline (P2-INF-01)."""
    try:
        data = await asyncio.wait_for(
            run_in_threadpool(service.ingest_sync_batch, agent.device_id, payload),
            timeout=settings.sync_request_timeout_seconds,
        )
    except TimeoutError:
        raise AppError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL",
            "انتهت مهلة معالجة دفعة المزامنة قبل اكتمالها.",
        ) from None
    return success_response(data)
