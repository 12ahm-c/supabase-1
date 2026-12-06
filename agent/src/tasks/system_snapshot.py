"""Collect a bounded, read-only snapshot for a user-requested computer check."""

from __future__ import annotations

import os
import platform
import time
from datetime import datetime, timezone
from typing import Any


def collect_computer_snapshot(_parameters: dict[str, Any]) -> dict[str, Any]:
    """Return current measurements and a small process sample without thresholds.

    Process paths, command lines, usernames, and environment variables are
    deliberately excluded. Access-denied processes are skipped rather than
    causing the entire check to fail.
    """
    import psutil

    cpu_percent = round(float(psutil.cpu_percent(interval=0.15)), 1)
    memory = psutil.virtual_memory()
    drive = os.environ.get("SystemDrive", "C:") + os.sep
    disk = psutil.disk_usage(drive)

    # Prime per-process CPU counters, then take one bounded sample. Restrict
    # enumeration to the first 512 entries to keep the check predictable.
    candidates = []
    process_sample_truncated = False
    try:
        for index, process in enumerate(psutil.process_iter(attrs=["pid", "name"])):
            if index >= 512:
                process_sample_truncated = True
                break
            try:
                process.cpu_percent(interval=None)
                candidates.append(process)
            except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
                continue
    except (psutil.Error, OSError):
        candidates = []

    time.sleep(0.12)
    processes = []
    for process in candidates:
        try:
            info = process.info
            processes.append({
                "pid": int(info["pid"]),
                "name": str(info.get("name") or "Unknown")[:120],
                "cpuPercent": round(float(process.cpu_percent(interval=None)), 1),
                "memoryPercent": round(float(process.memory_percent()), 1),
            })
        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess, OSError, TypeError, ValueError):
            continue

    top_cpu = sorted(processes, key=lambda item: item["cpuPercent"], reverse=True)[:5]
    top_memory = sorted(processes, key=lambda item: item["memoryPercent"], reverse=True)[:5]
    battery = None
    battery_status = "unavailable"
    try:
        reading = psutil.sensors_battery()
        if reading is not None and reading.percent is not None:
            value = float(reading.percent)
            if 0 <= value <= 100:
                battery = round(value, 1)
                battery_status = "available"
    except (psutil.Error, OSError, AttributeError, NotImplementedError, TypeError, ValueError):
        pass

    temperature = None
    temperature_status = "unavailable"
    try:
        readings = psutil.sensors_temperatures()
        plausible = []
        for entries in (readings or {}).values():
            for entry in entries or []:
                try:
                    value = float(entry.current)
                except (AttributeError, TypeError, ValueError):
                    continue
                if 0 < value <= 150:
                    plausible.append(value)
        if plausible:
            temperature = round(max(plausible), 1)
            temperature_status = "available"
    except (psutil.Error, OSError, AttributeError, NotImplementedError, TypeError, ValueError):
        pass

    uptime_seconds = max(0, int(time.time() - psutil.boot_time()))
    return {
        "observedAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "operatingSystem": platform.platform()[:160],
        "uptimeSeconds": uptime_seconds,
        "cpuPercent": min(max(cpu_percent, 0.0), 100.0),
        "ram": {
            "percent": min(max(round(float(memory.percent), 1), 0.0), 100.0),
            "usedMb": int(memory.used // 1_048_576),
            "totalMb": int(memory.total // 1_048_576),
        },
        "storage": {
            "drive": drive[:3],
            "usedPercent": min(max(round(float(disk.percent), 1), 0.0), 100.0),
            "freeGb": round(float(disk.free / 1_073_741_824), 2),
        },
        "battery": {"percent": battery, "status": battery_status},
        "temperature": {"celsius": temperature, "status": temperature_status},
        "processSampleCount": len(processes),
        "processSampleTruncated": process_sample_truncated,
        "topCpuProcesses": top_cpu,
        "topMemoryProcesses": top_memory,
        "limitations": [
            "Process sampling is limited to the first 512 visible processes.",
            "Process paths, command lines, user names, and environment values are not collected.",
            "Temperature is not included because reliable Windows sensor availability varies by hardware.",
            "Measurements are observations and are not compared with unapproved alert thresholds.",
        ],
    }
