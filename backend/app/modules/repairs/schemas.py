"""Validated repair decision and Agent result DTOs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RepairDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    acknowledgedRisks: bool
    note: str | None = Field(default=None, max_length=500)


class VerificationResult(BaseModel):
    performed: bool
    status: Literal["improved", "unchanged", "worsened", "failed"]
    beforeMetricsOrState: dict = Field(default_factory=dict)
    afterMetricsOrState: dict = Field(default_factory=dict)
    verifiedAt: datetime

    @field_validator("verifiedAt")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("verifiedAt must include a timezone")
        return value


class RepairResult(BaseModel):
    proposalId: str
    approvalId: str
    actionKey: str = Field(min_length=1, max_length=120)
    executionStatus: Literal["succeeded", "failed", "rejected_by_agent"]
    executedAt: datetime
    verification: VerificationResult
    errorMessage: str | None = Field(default=None, max_length=2000)

    @field_validator("executedAt")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("executedAt must include a timezone")
        return value
