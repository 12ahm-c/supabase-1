"""FastAPI routers for /v1/devices and /v1/agent/link/complete."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.envelope import success_response
from app.db.client import DatabaseClient, get_db_client
from app.modules.devices.repository import DevicesRepository
from app.modules.devices.schemas import AgentLinkCompleteRequest, LinkRequestCreate
from app.modules.devices.service import DevicesService

devices_router = APIRouter(prefix="/devices", tags=["Devices"])
agent_link_router = APIRouter(prefix="/agent", tags=["Agent Linking"])


def get_devices_service(
    db: DatabaseClient = Depends(get_db_client),
    settings: Settings = Depends(get_settings),
) -> DevicesService:
    """Build DevicesService instance."""
    return DevicesService(DevicesRepository(db), settings)


@devices_router.get("/current", status_code=status.HTTP_200_OK)
def get_current_device(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: DevicesService = Depends(get_devices_service),
) -> dict:
    return success_response(service.get_current_device(current_user.user_id))


@devices_router.post("/link-requests", status_code=status.HTTP_201_CREATED)
def create_link_request(
    payload: LinkRequestCreate,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: DevicesService = Depends(get_devices_service),
) -> dict:
    return success_response(service.create_link_request(current_user.user_id, payload))


@devices_router.post("/current/credentials/revoke", status_code=status.HTTP_200_OK)
def revoke_current_credentials(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: DevicesService = Depends(get_devices_service),
) -> dict:
    return success_response(service.revoke_credentials(current_user.user_id))


@devices_router.delete("/current", status_code=status.HTTP_204_NO_CONTENT)
def unlink_current_device(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    deleteDeviceData: bool = Query(default=False),
    service: DevicesService = Depends(get_devices_service),
) -> Response:
    service.delete_current_device(current_user.user_id, delete_device_data=deleteDeviceData)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@agent_link_router.post("/link/complete", status_code=status.HTTP_201_CREATED)
def complete_agent_link(
    payload: AgentLinkCompleteRequest,
    service: DevicesService = Depends(get_devices_service),
) -> dict:
    return success_response(service.complete_agent_link(payload))
