"""Pydantic schemas for Agent heartbeat and batch sync matching docs/api-contract.md §6.1-6.2."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


SensorStatus = Literal["available", "unavailable"]


class SensorAvailability(BaseModel):
    """Sensor availability declared in heartbeat."""

    battery: SensorStatus
    temperature: SensorStatus


class TimestampedInput(BaseModel):
    """Shared UTC-aware timestamp validation for collected records."""

    occurredAt: datetime

    @field_validator("occurredAt")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value


class HeartbeatRequest(BaseModel):
    """POST /v1/agent/heartbeat payload."""

    agentVersion: str = Field(min_length=1, max_length=32)
    localQueueSize: int = Field(ge=0)
    sensorAvailability: SensorAvailability
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value


class MetricSampleInput(TimestampedInput):
    """Single periodic metric sample collected by Windows 11 Agent."""

    clientRecordId: UUID
    cpuPercent: float = Field(ge=0.0, le=100.0)
    ramPercent: float = Field(ge=0.0, le=100.0)
    ramUsedMb: int = Field(ge=0)
    ramTotalMb: int = Field(gt=0)
    storageUsedPercent: float = Field(ge=0.0, le=100.0)
    storageFreeGb: float = Field(ge=0.0)
    batteryPercent: float | None = Field(default=None, ge=0.0, le=100.0)
    batteryStatus: SensorStatus = "unavailable"
    temperatureC: float | None = Field(default=None, ge=-50.0, le=200.0)
    temperatureStatus: SensorStatus = "unavailable"

    @model_validator(mode="after")
    def validate_sensor_honesty(self) -> "MetricSampleInput":
        """Enforce sensor honesty: unavailable sensors must carry null values."""
        if self.batteryStatus == "unavailable" and self.batteryPercent is not None:
            raise ValueError("batteryPercent must be null when batteryStatus is unavailable")
        if self.batteryStatus == "available" and self.batteryPercent is None:
            raise ValueError("batteryPercent is required when batteryStatus is available")
        if self.temperatureStatus == "unavailable" and self.temperatureC is not None:
            raise ValueError("temperatureC must be null when temperatureStatus is unavailable")
        if self.temperatureStatus == "available" and self.temperatureC is None:
            raise ValueError("temperatureC is required when temperatureStatus is available")
        return self


class SystemEventInput(TimestampedInput):
    """Single sanitized Windows Event Log entry."""

    clientRecordId: UUID
    logSource: str = Field(min_length=1, max_length=64)
    eventCode: str = Field(min_length=1, max_length=64)
    severity: Literal["info", "warning", "error", "critical"]
    providerName: str | None = Field(default=None, max_length=160)
    summary: str = Field(min_length=1, max_length=2000)


class SoftwareChangeInput(TimestampedInput):
    """Single installed/removed/updated software change."""

    clientRecordId: UUID
    action: Literal["installed", "removed", "updated"]
    softwareName: str = Field(min_length=1, max_length=256)
    version: str | None = Field(default=None, max_length=128)
    publisher: str | None = Field(default=None, max_length=256)


class SoftwareUpdateInput(TimestampedInput):
    """Single OS/driver/system component update record."""

    clientRecordId: UUID
    updateType: Literal["os", "driver", "system_component"]
    title: str = Field(min_length=1, max_length=512)
    version: str | None = Field(default=None, max_length=128)
    status: Literal["installed", "pending", "failed"]


class SyncBatchRequest(BaseModel):
    """POST /v1/agent/sync/batch payload."""

    batchId: UUID
    metricSamples: list[MetricSampleInput] = Field(default_factory=list, max_length=500)
    systemEvents: list[SystemEventInput] = Field(default_factory=list, max_length=500)
    softwareChanges: list[SoftwareChangeInput] = Field(default_factory=list, max_length=500)
    softwareUpdates: list[SoftwareUpdateInput] = Field(default_factory=list, max_length=500)
