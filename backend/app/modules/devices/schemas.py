"""Pydantic schemas for the Devices & Linking module matching docs/api-contract.md §4."""

from pydantic import BaseModel, Field


class LinkRequestCreate(BaseModel):
    """POST /devices/link-requests payload."""

    userConsentConfirmed: bool


class AgentDeviceInfo(BaseModel):
    """Device metadata submitted by Python Agent during linking."""

    deviceName: str = Field(min_length=1, max_length=120)
    osName: str = Field(min_length=1, max_length=60)
    osVersion: str = Field(min_length=1, max_length=60)
    architecture: str = Field(min_length=1, max_length=32)
    agentVersion: str = Field(min_length=1, max_length=32)


class AgentLinkCompleteRequest(BaseModel):
    """POST /agent/link/complete payload."""

    linkingCode: str = Field(min_length=4, max_length=32)
    explicitConsentAccepted: bool
    deviceInfo: AgentDeviceInfo
