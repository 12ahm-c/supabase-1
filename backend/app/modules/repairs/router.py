"""Contract-aligned assisted repair APIs; actions remain disabled without approval."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import AuthenticatedAgent, AuthenticatedUser, get_current_agent, get_current_user
from app.core.envelope import success_response
from app.core.exceptions import AppError
from app.db.client import DatabaseClient, get_db_client
from app.modules.repairs.schemas import RepairDecision, RepairResult
from app.modules.repairs.service import RepairService


router = APIRouter(tags=["Assisted Repairs"])
agent_router = APIRouter(prefix="/agent", tags=["Agent Repairs"])


def get_repair_service(db: DatabaseClient = Depends(get_db_client)) -> RepairService:
    return RepairService(db)


@router.get("/repairs/proposals")
def list_proposals(user: Annotated[AuthenticatedUser, Depends(get_current_user)], page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), status: str | None = None, service: RepairService = Depends(get_repair_service)):
    allowed = {"pending_approval", "approved", "rejected", "queued_for_agent", "executing", "completed", "failed"}
    if status is not None and status not in allowed:
        raise AppError(400, "VALIDATION_ERROR", "Invalid repair proposal status.")
    data, meta = service.list(user.user_id, page, limit, status)
    return success_response(data, meta)


@router.get("/repairs/proposals/{proposal_id}")
def get_proposal(proposal_id: str, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: RepairService = Depends(get_repair_service)):
    return success_response(service.detail(user.user_id, proposal_id))


@router.post("/repairs/proposals/{proposal_id}/decision")
def decide_proposal(proposal_id: str, payload: RepairDecision, user: Annotated[AuthenticatedUser, Depends(get_current_user)], service: RepairService = Depends(get_repair_service)):
    return success_response(service.decide(user.user_id, proposal_id, payload.decision, payload.acknowledgedRisks, payload.note))


@agent_router.post("/repairs/{execution_id}/result")
def submit_repair_result(execution_id: str, payload: RepairResult, agent: Annotated[AuthenticatedAgent, Depends(get_current_agent)], service: RepairService = Depends(get_repair_service)):
    return success_response(service.record_result(agent.device_id, execution_id, payload.model_dump(mode="json")))
