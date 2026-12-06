"""Pydantic schemas for the Auth module matching docs/api-contract.md §3."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    """POST /auth/register request payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    fullName: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    """POST /auth/login request payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """POST /auth/refresh request payload."""

    refreshToken: str = Field(min_length=1)


class ProfileDTO(BaseModel):
    """Profile DTO (api-contract.md §13.1)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    fullName: str | None = None
    createdAt: str
