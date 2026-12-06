"""Agent-only endpoints for transient work requested in chat."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.dependencies import AuthenticatedAgent, AuthenticatedUser, get_current_agent, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, get_db_client
from app.modules.workspace.service import workspace_broker

agent_router = APIRouter(prefix="/agent/workspace", tags=["Agent Workspace"])
router = APIRouter(prefix="/workspace", tags=["Computer Actions"])


class TaskResult(BaseModel):
    status: str = "completed"
    result: dict = Field(default_factory=dict)


class OpenRequest(BaseModel):
    searchTaskId: str
    path: str = Field(min_length=1, max_length=2048)
    approved: bool


class ActionDecision(BaseModel):
    actionId: str = Field(min_length=36, max_length=36)
    approved: bool


@router.post("/open")
def open_item(payload: OpenRequest, user: Annotated[AuthenticatedUser, Depends(get_current_user)], db: DatabaseClient = Depends(get_db_client)):
    with db.connection() as conn:
        device = conn.execute("SELECT id FROM devices WHERE user_id=? AND is_active=? LIMIT 1", (user.user_id, db.bool_val(True))).fetchone()
    if device is None:
        raise AppError(409, "DEVICE_NOT_LINKED", "Connect a computer before opening a local file.")
    task = workspace_broker.request_open(str(device["id"]), payload.searchTaskId, payload.path, payload.approved)
    result = workspace_broker.wait(task["taskId"], timeout=60)
    return success_response({"status":result["status"],"result":result.get("result")})


@router.post("/actions/decision")
def decide_action(payload: ActionDecision, user: Annotated[AuthenticatedUser, Depends(get_current_user)], db: DatabaseClient = Depends(get_db_client)):
    with db.connection() as conn:
        device = conn.execute("SELECT id, agent_version FROM devices WHERE user_id=? AND is_active=? LIMIT 1", (user.user_id, db.bool_val(True))).fetchone()
    if device is None:
        raise AppError(409, "DEVICE_NOT_LINKED", "Connect a computer before running an action.")
    version = tuple(int(part) for part in str(device["agent_version"]).split(".") if part.isdigit())
    if version < (1, 0, 15):
        raise AppError(409, "AGENT_UPDATE_REQUIRED", "Update the computer assistant to version 1.0.15 before running actions.")
    task = workspace_broker.decide_action(str(device["id"]), payload.actionId, payload.approved)
    if not payload.approved:
        return success_response({"status": "cancelled", "result": {"message": "Action cancelled. No changes were made."}})
    result = workspace_broker.wait(task["taskId"], timeout=180)
    return success_response({"status": result["status"], "result": result.get("result") or {}})


@agent_router.get("/tasks/pending")
def pending(agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)]):
    return success_response({"tasks": workspace_broker.pending(agent.device_id)})


@agent_router.post("/tasks/{task_id}/result")
def record(task_id: str, payload: TaskResult, agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)]):
    return success_response(workspace_broker.record(agent.device_id, task_id, payload.model_dump()))
