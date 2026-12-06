"""FastAPI endpoints for hybrid diagnostics, knowledge, Agent tasks, and chat."""

import json
import queue
import threading
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse

from app.core.dependencies import AuthenticatedAgent, AuthenticatedUser, get_current_agent, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, get_db_client
from app.modules.diagnostics.schemas import CreateChatMessage, CreateChatSession, CreateDiagnosticSession, DiagnosticResult
from app.modules.diagnostics.service import ChatService, DiagnosticService, KnowledgeService
from app.modules.repairs.service import RepairService


router = APIRouter(tags=["Diagnostics & Chat"])
agent_router = APIRouter(prefix="/agent", tags=["Agent Diagnostics"])


def get_diagnostic_service(db: DatabaseClient = Depends(get_db_client)) -> DiagnosticService:
    return DiagnosticService(db)


def get_chat_service(db: DatabaseClient = Depends(get_db_client)) -> ChatService:
    return ChatService(db)


def get_knowledge_service(db: DatabaseClient = Depends(get_db_client)) -> KnowledgeService:
    return KnowledgeService(db)


def get_repair_service(db: DatabaseClient = Depends(get_db_client)) -> RepairService:
    return RepairService(db)


@router.post("/diagnostics/sessions")
def create_diagnostic_session(payload: CreateDiagnosticSession, response: Response, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: DiagnosticService = Depends(get_diagnostic_service)):
    data, code = service.create(user.user_id, payload.symptomDescription, payload.source)
    response.status_code = code
    return success_response(data)


@router.get("/diagnostics/sessions")
def list_diagnostic_sessions(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), status: str | None = None, service: DiagnosticService = Depends(get_diagnostic_service)):
    statuses = {"waiting_for_agent", "running", "needs_more_checks", "completed", "undetermined", "failed"}
    if status is not None and status not in statuses:
        raise AppError(400, "VALIDATION_ERROR", "Invalid diagnostic status.")
    data, meta = service.list(user.user_id, page, limit, status)
    return success_response(data, meta)


@router.get("/diagnostics/sessions/{session_id}")
def get_diagnostic_session(session_id: str, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: DiagnosticService = Depends(get_diagnostic_service)):
    return success_response(service.detail(user.user_id, session_id))


@router.get("/knowledge-articles/{article_id}")
def get_knowledge_article(article_id: str, _user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: KnowledgeService = Depends(get_knowledge_service)):
    return success_response(service.get(article_id))


@agent_router.get("/tasks/pending")
def pending_agent_tasks(agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)], service: DiagnosticService = Depends(get_diagnostic_service), repairs: RepairService = Depends(get_repair_service)):
    return success_response({"diagnosticTasks": service.pending_tasks(agent.device_id), "repairTasks": repairs.pending_tasks(agent.device_id)})


@agent_router.post("/tasks/{task_id}/diagnostic-result")
def submit_diagnostic_result(task_id: str, payload: DiagnosticResult, agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)], service: DiagnosticService = Depends(get_diagnostic_service)):
    return success_response(service.record_result(agent.device_id, task_id, payload.model_dump(mode="json")))


@router.get("/chat/sessions")
def list_chat_sessions(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), service: ChatService = Depends(get_chat_service)):
    data, meta = service.sessions(user.user_id, page, limit)
    return success_response(data, meta)


@router.post("/chat/sessions", status_code=201)
def create_chat_session(payload: CreateChatSession, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: ChatService = Depends(get_chat_service)):
    return success_response(service.create_session(user.user_id, payload.title, payload.diagnosticSessionId))


@router.get("/chat/sessions/{session_id}/messages")
def list_chat_messages(session_id: str, user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), service: ChatService = Depends(get_chat_service)):
    data, meta = service.messages(user.user_id, session_id, page, limit)
    return success_response(data, meta)


@router.post("/chat/sessions/{session_id}/messages", status_code=201)
def send_chat_message(session_id: str, payload: CreateChatMessage, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: ChatService = Depends(get_chat_service)):
    return success_response(service.send(user.user_id, session_id, payload.content))


@router.post("/chat/sessions/{session_id}/messages/stream")
def send_chat_message_stream(session_id: str, payload: CreateChatMessage, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: ChatService = Depends(get_chat_service)):
    events: queue.Queue = queue.Queue(maxsize=64)
    finished = object()

    def publish_content(text: str) -> None:
        events.put(("delta", {"text": text}))

    def work() -> None:
        try:
            events.put(("status", {"status": "thinking"}))
            result = service.send(user.user_id, session_id, payload.content, on_content_chunk=publish_content)
            events.put(("result", success_response(result)))
        except AppError as exc:
            events.put(("error", {"code": exc.code, "message": exc.message, "fields": exc.fields}))
        except Exception:
            events.put(("error", {"code": "INTERNAL", "message": "The assistant could not complete this response."}))
        finally:
            events.put(("done", finished))

    def stream_events():
        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        while True:
            try:
                name, data = events.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if name == "done":
                break
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"

    return StreamingResponse(stream_events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
