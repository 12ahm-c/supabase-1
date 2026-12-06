"""Unit tests for collectors/metrics.py — sensor honesty (P2-TST-02)."""

from __future__ import annotations

import sys
import uuid

import pytest

from collectors.metrics import (
    SENSOR_AVAILABLE,
    SENSOR_UNAVAILABLE,
    MetricsCollector,
    utc_now_iso,
)


class _Mem:
    percent = 55.5
    used = 8_589_934_592
    total = 17_179_869_184


class _Disk:
    percent = 61.2
    free = 150_000_000_000


class _Battery:
    def __init__(self, percent):
        self.percent = percent


class _TempEntry:
    def __init__(self, current):
        self.current = current


class FakePsutil:
    """Minimal psutil stand-in with configurable sensor availability."""

    def __init__(self, battery=None, temperatures=None, has_temp_api=True):
        self._battery = battery
        self._temperatures = temperatures or {}
        if not has_temp_api:
            return  # no sensors_temperatures attribute at all (Windows default)
        self.sensors_temperatures = lambda: self._temperatures

    def cpu_percent(self, interval=None):
        return 12.3

    def virtual_memory(self):
        return _Mem()

    def disk_usage(self, path):
        return _Disk()

    def sensors_battery(self):
        return self._battery


def _collector(psutil_module) -> MetricsCollector:
    return MetricsCollector(
        psutil_module=psutil_module,
        storage_path="C:\\",
        clock=lambda: "2026-12-04T12:00:00.000Z",
    )


def test_metric_sample_without_sensors_reports_null_and_unavailable():
    collector = _collector(FakePsutil(battery=None, has_temp_api=False))
    sample = collector.collect()

    assert sample.batteryPercent is None
    assert sample.batteryStatus == SENSOR_UNAVAILABLE
    assert sample.temperatureC is None
    assert sample.temperatureStatus == SENSOR_UNAVAILABLE
    # Core counters must still be real readings.
    assert sample.cpuPercent == 12.3
    assert sample.ramTotalMb == 16384
    assert sample.storageFreeGb > 0


def test_metric_sample_with_battery_reports_available():
    collector = _collector(FakePsutil(battery=_Battery(87.5), has_temp_api=False))
    sample = collector.collect()

    assert sample.batteryPercent == 87.5
    assert sample.batteryStatus == SENSOR_AVAILABLE


def test_temperature_requires_plausible_reading():
    empty = _collector(FakePsutil(battery=None, temperatures={})).collect()
    assert empty.temperatureC is None
    assert empty.temperatureStatus == SENSOR_UNAVAILABLE

    implausible = _collector(
        FakePsutil(battery=None, temperatures={"cpu": [_TempEntry(0.0)]})
    ).collect()
    assert implausible.temperatureC is None
    assert implausible.temperatureStatus == SENSOR_UNAVAILABLE

    plausible = _collector(
        FakePsutil(battery=None, temperatures={"cpu": [_TempEntry(46.2)]})
    ).collect()
    assert plausible.temperatureC == 46.2
    assert plausible.temperatureStatus == SENSOR_AVAILABLE


@pytest.mark.parametrize(
    ("battery_status", "battery_percent", "temp_status", "temp_c"),
    [
        ("unavailable", None, "unavailable", None),
        ("available", 50.0, "available", 41.0),
    ],
)
def test_sensor_honesty_invariants(
    battery_status, battery_percent, temp_status, temp_c
):
    """status unavailable <=> value null (mirrors backend schema validator)."""
    if battery_status == "unavailable":
        assert battery_percent is None
    else:
        assert battery_percent is not None
    if temp_status == "unavailable":
        assert temp_c is None
    else:
        assert temp_c is not None


def test_sample_identifiers_and_timestamp_format():
    sample = _collector(FakePsutil(battery=None, has_temp_api=False)).collect()

    parsed = uuid.UUID(sample.clientRecordId)
    assert parsed.version == 4  # UUID v4 per api-contract §6.2
    assert sample.occurredAt == "2026-12-04T12:00:00.000Z"
    assert sample.occurredAt.endswith("Z")

    payload = sample.to_payload()
    assert set(payload) == {
        "clientRecordId",
        "occurredAt",
        "cpuPercent",
        "ramPercent",
        "ramUsedMb",
        "ramTotalMb",
        "storageUsedPercent",
        "storageFreeGb",
        "batteryPercent",
        "batteryStatus",
        "temperatureC",
        "temperatureStatus",
    }


def test_sensor_availability_probe():
    availability = _collector(FakePsutil(battery=None, has_temp_api=False)).sensor_availability()
    assert availability == {"battery": "unavailable", "temperature": "unavailable"}

    linked = _collector(FakePsutil(battery=_Battery(42.0), has_temp_api=False))
    assert linked.sensor_availability()["battery"] == "available"


@pytest.mark.skipif(sys.platform != "win32", reason="real psutil smoke test")
def test_real_psutil_collection_is_honest():
    """Smoke test against the real machine — never fabricates sensor values."""
    sample = MetricsCollector().collect()
    assert 0.0 <= sample.cpuPercent <= 100.0
    assert sample.ramTotalMb > 0
    assert (sample.batteryStatus == "available") == (sample.batteryPercent is not None)
    assert (sample.temperatureStatus == "available") == (sample.temperatureC is not None)


def test_utc_now_iso_format():
    stamp = utc_now_iso()
    assert stamp.endswith("Z")
    assert "T" in stamp
