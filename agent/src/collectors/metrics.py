"""Periodic performance metrics collector (Phase 2 — P2-AG-02).

Collects CPU %, RAM %/used/total, and storage used %/free GB. Battery and
temperature are read **only** when a reliable Windows sensor reports them;
otherwise the value is ``null`` and the status is ``"unavailable"``
(`FR-03` sensor honesty — values are never fabricated).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
import uuid
from typing import Any, Callable

SENSOR_AVAILABLE = "available"
SENSOR_UNAVAILABLE = "unavailable"

_MB = 1_048_576
_GB = 1_073_741_824

# Plausibility window for temperature readings. Values outside this range are
# treated as unreliable sensor noise and reported as unavailable instead.
TEMP_MIN_C = 0.0
TEMP_MAX_C = 150.0


def utc_now_iso() -> str:
    """Current time as ISO 8601 UTC with millisecond precision (``...Z``)."""
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class MetricSample:
    """One metric sample shaped like api-contract.md §6.2 metricSamples item."""

    clientRecordId: str
    occurredAt: str
    cpuPercent: float
    ramPercent: float
    ramUsedMb: int
    ramTotalMb: int
    storageUsedPercent: float
    storageFreeGb: float
    batteryPercent: float | None
    batteryStatus: str
    temperatureC: float | None
    temperatureStatus: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "clientRecordId": self.clientRecordId,
            "occurredAt": self.occurredAt,
            "cpuPercent": self.cpuPercent,
            "ramPercent": self.ramPercent,
            "ramUsedMb": self.ramUsedMb,
            "ramTotalMb": self.ramTotalMb,
            "storageUsedPercent": self.storageUsedPercent,
            "storageFreeGb": self.storageFreeGb,
            "batteryPercent": self.batteryPercent,
            "batteryStatus": self.batteryStatus,
            "temperatureC": self.temperatureC,
            "temperatureStatus": self.temperatureStatus,
        }

    @property
    def sensor_availability(self) -> dict[str, str]:
        return {"battery": self.batteryStatus, "temperature": self.temperatureStatus}


class MetricsCollector:
    """Reads host performance counters through psutil (injectable for tests)."""

    def __init__(
        self,
        psutil_module: Any | None = None,
        storage_path: str | None = None,
        clock: Callable[[], str] = utc_now_iso,
    ) -> None:
        self._psutil = psutil_module
        self._storage_path = storage_path or (
            os.environ.get("SystemDrive", "C:") + os.sep
        )
        self._clock = clock

    @property
    def psutil(self) -> Any:
        if self._psutil is None:
            import psutil  # deferred so tests can inject a fake module

            self._psutil = psutil
        return self._psutil

    def warmup(self) -> None:
        """Prime cpu_percent() so the first real sample is not a bogus 0 %."""
        try:
            self.psutil.cpu_percent(interval=None)
        except Exception:  # noqa: BLE001 - warmup must never break startup
            pass

    def _read_battery(self) -> tuple[float | None, str]:
        """Return (percent, status); unavailable unless a real reading exists."""
        getter = getattr(self.psutil, "sensors_battery", None)
        if getter is None:
            return None, SENSOR_UNAVAILABLE
        try:
            battery = getter()
        except (OSError, RuntimeError, NotImplementedError, AttributeError):
            return None, SENSOR_UNAVAILABLE
        if battery is None:
            return None, SENSOR_UNAVAILABLE
        percent = getattr(battery, "percent", None)
        if percent is None:
            return None, SENSOR_UNAVAILABLE
        try:
            value = float(percent)
        except (TypeError, ValueError):
            return None, SENSOR_UNAVAILABLE
        if not 0.0 <= value <= 100.0:
            return None, SENSOR_UNAVAILABLE
        return round(value, 1), SENSOR_AVAILABLE

    def _read_temperature(self) -> tuple[float | None, str]:
        """Return (°C, status); unavailable unless a plausible reading exists."""
        getter = getattr(self.psutil, "sensors_temperatures", None)
        if getter is None:
            return None, SENSOR_UNAVAILABLE
        try:
            readings = getter()
        except (OSError, RuntimeError, NotImplementedError, AttributeError):
            return None, SENSOR_UNAVAILABLE
        if not readings:
            return None, SENSOR_UNAVAILABLE

        plausible: list[float] = []
        for entries in readings.values():
            for entry in entries or []:
                current = getattr(entry, "current", None)
                if current is None:
                    continue
                try:
                    value = float(current)
                except (TypeError, ValueError):
                    continue
                if TEMP_MIN_C < value <= TEMP_MAX_C:
                    plausible.append(value)
        if not plausible:
            return None, SENSOR_UNAVAILABLE
        return round(max(plausible), 1), SENSOR_AVAILABLE

    def sensor_availability(self) -> dict[str, str]:
        """Fresh battery/temperature availability probe for the heartbeat."""
        _, battery_status = self._read_battery()
        _, temp_status = self._read_temperature()
        return {"battery": battery_status, "temperature": temp_status}

    def collect(self) -> MetricSample:
        """Take one honest metric sample (raises if core counters unreadable)."""
        p = self.psutil

        cpu_percent = round(float(p.cpu_percent(interval=None)), 1)

        memory = p.virtual_memory()
        ram_percent = round(float(memory.percent), 1)
        ram_used_mb = int(memory.used // _MB)
        ram_total_mb = int(memory.total // _MB)
        if ram_total_mb <= 0:
            raise RuntimeError("unreadable memory total")

        disk = p.disk_usage(self._storage_path)
        storage_used_percent = round(float(disk.percent), 1)
        storage_free_gb = round(float(disk.free / _GB), 2)

        battery_percent, battery_status = self._read_battery()
        temperature_c, temperature_status = self._read_temperature()

        return MetricSample(
            clientRecordId=str(uuid.uuid4()),
            occurredAt=self._clock(),
            cpuPercent=min(max(cpu_percent, 0.0), 100.0),
            ramPercent=min(max(ram_percent, 0.0), 100.0),
            ramUsedMb=max(ram_used_mb, 0),
            ramTotalMb=ram_total_mb,
            storageUsedPercent=min(max(storage_used_percent, 0.0), 100.0),
            storageFreeGb=max(storage_free_gb, 0.0),
            batteryPercent=battery_percent,
            batteryStatus=battery_status,
            temperatureC=temperature_c,
            temperatureStatus=temperature_status,
        )
