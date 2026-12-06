"""FastAPI router for /v1/auth endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.envelope import success_response
from app.db.client import DatabaseClient, get_db_client
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import LoginRequest, RefreshRequest, RegisterRequest
from app.modules.auth.service import AuthService
from app.modules.devices.repository import DevicesRepository

router = APIRouter(prefix="/auth", tags=["Auth"])


def get_auth_service(
    db: DatabaseClient = Depends(get_db_client),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    """Build AuthService with repositories."""
    return AuthService(
        auth_repo=AuthRepository(db),
        devices_repo=DevicesRepository(db),
        settings=settings,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    service: AuthService = Depends(get_auth_service),
) -> dict:
    return success_response(service.register(payload))


@router.post("/login", status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    service: AuthService = Depends(get_auth_service),
) -> dict:
    return success_response(service.login(payload))


@router.post("/refresh", status_code=status.HTTP_200_OK)
def refresh(
    payload: RefreshRequest,
    service: AuthService = Depends(get_auth_service),
) -> dict:
    return success_response(service.refresh(payload))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: AuthService = Depends(get_auth_service),
) -> Response:
    service.logout(current_user.token_jti)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", status_code=status.HTTP_200_OK)
def get_me(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: AuthService = Depends(get_auth_service),
) -> dict:
    return success_response(service.get_me(current_user.user_id))
