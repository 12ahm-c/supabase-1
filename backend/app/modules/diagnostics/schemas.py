"""Validated request DTOs for diagnostics and chat."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CreateDiagnosticSession(BaseModel):
    symptomDescription: str | None = Field(default=None, max_length=1000)
    source: Literal["manual_user_request", "chat_escalation"]


class DiagnosticResult(BaseModel):
    sessionId: str
    checkKey: str = Field(min_length=1, max_length=120)
    status: Literal["completed", "failed", "unavailable"]
    observedAt: datetime
    rawFindings: dict = Field(default_factory=dict)
    errorMessage: str | None = Field(default=None, max_length=2000)

    @field_validator("observedAt")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observedAt must include a timezone")
        return value


class CreateChatSession(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    diagnosticSessionId: str | None = None


class CreateChatMessage(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
