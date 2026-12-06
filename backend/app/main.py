"""FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.jobs.scheduler import start_scheduler

from app.core.config import get_settings
from app.core.envelope import success_response
from app.core.exceptions import register_exception_handlers
from app.core.logging import request_logging_middleware
from app.db.client import get_db_client
from app.modules.auth.router import router as auth_router
from app.modules.devices.router import agent_link_router, devices_router
from app.modules.privacy.router import router as privacy_router
from app.modules.history.router import router as history_router
from app.modules.reports.router import router as reports_router
from app.modules.telemetry.router import router as telemetry_agent_router, web_router as telemetry_web_router
from app.modules.diagnostics.router import router as diagnostics_router, agent_router as diagnostics_agent_router
from app.modules.repairs.router import router as repairs_router, agent_router as repairs_agent_router
from app.modules.workspace.router import router as workspace_router, agent_router as workspace_agent_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    get_db_client()

    app = FastAPI(
        title="Smart PC Technician API (فني حاسوب ذكي)",
        version="1.0.0-phase1",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    @app.on_event("startup")
    def start_phase3_scheduler() -> None:
        app.state.phase3_scheduler = start_scheduler(get_db_client(), settings)

    @app.on_event("shutdown")
    def stop_phase3_scheduler() -> None:
        running = getattr(app.state, "phase3_scheduler", None)
        if running:
            event, thread = running
            event.set()
            thread.join(timeout=5)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(request_logging_middleware)
    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    def health_check() -> dict:
        return success_response({"status": "ok", "phase": 2})

    app.include_router(auth_router, prefix="/v1")
    app.include_router(devices_router, prefix="/v1")
    app.include_router(agent_link_router, prefix="/v1")
    app.include_router(telemetry_agent_router, prefix="/v1")
    app.include_router(telemetry_web_router, prefix="/v1")
    app.include_router(privacy_router, prefix="/v1")
    app.include_router(history_router, prefix="/v1")
    app.include_router(reports_router, prefix="/v1")
    app.include_router(diagnostics_router, prefix="/v1")
    app.include_router(diagnostics_agent_router, prefix="/v1")
    app.include_router(repairs_router, prefix="/v1")
    app.include_router(repairs_agent_router, prefix="/v1")
    app.include_router(workspace_router, prefix="/v1")
    app.include_router(workspace_agent_router, prefix="/v1")

    return app


app = create_app()
