"""Windows Event Log collector with a data-driven scope and scrubbing (P2-AG-03).

Reads approved Windows event logs through PowerShell ``Get-WinEvent`` (no
admin rights required for the standard logs, no extra Python dependencies).
The scope — ``logSource`` / ``eventCode`` / ``severity`` / ``providerName`` —
is configuration-driven and stays empty-of-invented-content until approved
`ressources/` Event ID definitions are supplied (`ai-workflow.md` §5.2).
Every queued message is scrubbed of user paths, e-mails, and tokens before it
leaves the machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import subprocess
import uuid
from typing import Any, Callable

from config import SENSITIVE_LOG_PATTERN, AgentConfig

MAX_SUMMARY_LENGTH = 2000

# Windows event level codes -> contract severities (api-contract.md §6.2).
_LEVEL_TO_SEVERITY: dict[int, str] = {
    0: "info",  # verbose
    1: "critical",
    2: "error",
    3: "warning",
    4: "info",
    5: "info",  # informational (classic logs)
}
_SEVERITY_TO_LEVELS: dict[str, tuple[int, ...]] = {
    "critical": (1,),
    "error": (2,),
    "warning": (3,),
    "info": (4,),
}

_USER_PATH_PATTERN = re.compile(r"[A-Za-z]:\\Users\\[^\\\s\"']+")
_EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_WHITESPACE_PATTERN = re.compile(r"\s+")

FALLBACK_SUMMARY = "[بدون نص الرسالة]"


def scrub_summary(text: str | None) -> str:
    """Remove personal/sensitive data from an event message before queuing."""
    cleaned = text or ""
    cleaned = _USER_PATH_PATTERN.sub(r"[REDACTED]", cleaned)
    cleaned = _EMAIL_PATTERN.sub("[REDACTED]", cleaned)
    cleaned = SENSITIVE_LOG_PATTERN.sub("[REDACTED]", cleaned)
    cleaned = _WHITESPACE_PATTERN.sub(" ", cleaned).strip()
    if not cleaned:
        cleaned = FALLBACK_SUMMARY
    return cleaned[:MAX_SUMMARY_LENGTH]


def _to_utc_iso(raw: str) -> str:
    """Normalize any ISO 8601 timestamp to UTC milliseconds with ``Z``."""
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class EventScope:
    """Approved, configurable collection scope for Windows events."""

    log_sources: tuple[str, ...]
    severities: tuple[str, ...]
    event_codes: tuple[str, ...]
    provider_names: tuple[str, ...]
    max_events: int

    @classmethod
    def from_config(cls, config: AgentConfig) -> "EventScope":
        return cls(
            log_sources=config.event_log_sources,
            severities=config.event_severities,
            event_codes=config.event_codes,
            provider_names=config.event_provider_names,
            max_events=config.event_max_per_cycle,
        )


@dataclass(frozen=True)
class SystemEvent:
    """One sanitized Windows event shaped like api-contract.md §6.2."""

    clientRecordId: str
    occurredAt: str
    logSource: str
    eventCode: str
    severity: str
    providerName: str | None
    summary: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "clientRecordId": self.clientRecordId,
            "occurredAt": self.occurredAt,
            "logSource": self.logSource,
            "eventCode": self.eventCode,
            "severity": self.severity,
            "providerName": self.providerName,
            "summary": self.summary,
        }


def deterministic_event_id(log_source: str, event_code: str, occurred_at: str, provider: str | None) -> str:
    """Stable UUID v5 so re-reading the same event never duplicates records."""
    key = f"smart-pc-technician/event/{log_source}/{event_code}/{occurred_at}/{provider or ''}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_script(scope: EventScope, since: str | None = None) -> str:
    """Build the PowerShell query for the approved scope (no free commands)."""
    logs = ", ".join(_ps_quote(src) for src in scope.log_sources)
    levels: list[int] = []
    for severity in scope.severities:
        levels.extend(_SEVERITY_TO_LEVELS.get(severity, ()))
    level_literal = ", ".join(str(level) for level in sorted(set(levels)))
    ids: list[int] = []
    for code in scope.event_codes:
        try:
            ids.append(int(code))
        except ValueError:
            continue
    id_literal = ", ".join(str(event_id) for event_id in ids)

    return f"""
$ErrorActionPreference = 'Stop'
$logs = @({logs})
$levels = @({level_literal})
$ids = @({id_literal})
$since = {_ps_quote(since) if since else "''"}
$out = @()
foreach ($log in $logs) {{
  $fb = @{{ LogName = $log }}
  if ($levels.Count -gt 0) {{ $fb['Level'] = $levels }}
  if ($ids.Count -gt 0) {{ $fb['Id'] = $ids }}
  if ($since -ne '') {{
    try {{ $fb['StartTime'] = [datetime]::Parse($since, $null, [System.Globalization.DateTimeStyles]::RoundtripKind) }} catch {{ }}
  }}
  try {{ $events = Get-WinEvent -FilterHashtable $fb -MaxEvents {int(scope.max_events)} -ErrorAction Stop }}
  catch {{ continue }}
  foreach ($e in $events) {{
    $out += [pscustomobject]@{{
      LogSource = $log
      TimeCreated = $e.TimeCreated.ToUniversalTime().ToString('o')
      Id = $e.Id
      ProviderName = $e.ProviderName
      Level = $e.Level
      LevelDisplayName = $e.LevelDisplayName
      Message = $e.Message
    }}
  }}
}}
if ($out.Count -gt 0) {{ $out | ConvertTo-Json -Compress -Depth 3 }}
""".strip()


def run_powershell(script: str, timeout_seconds: float = 60.0) -> str:
    """Execute a read-only PowerShell query without opening a console window."""
    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        raise RuntimeError(f"event log query failed: {completed.stderr.strip()[:300]}")
    return completed.stdout


def _map_severity(raw: dict[str, Any]) -> str:
    level = raw.get("Level")
    if isinstance(level, int) and level in _LEVEL_TO_SEVERITY:
        return _LEVEL_TO_SEVERITY[level]
    name = str(raw.get("LevelDisplayName") or "").lower()
    for candidate in ("critical", "error", "warning"):
        if candidate in name:
            return candidate
    return "info"


def parse_events(raw_json: str, scope: EventScope, since: str | None = None) -> list[SystemEvent]:
    """Parse PowerShell JSON output into sanitized SystemEvent records."""
    text = (raw_json or "").strip()
    if not text or text == "null":
        return []
    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []

    since_dt: datetime | None = None
    if since:
        since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))

    events: list[SystemEvent] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue

        severity = _map_severity(raw)
        if scope.severities and severity not in scope.severities:
            continue

        provider = str(raw.get("ProviderName") or "").strip() or None
        if scope.provider_names and (provider or "") not in scope.provider_names:
            continue

        event_code = str(raw.get("Id") or "").strip()
        if not event_code:
            continue
        if scope.event_codes and event_code not in scope.event_codes:
            continue

        time_created = raw.get("TimeCreated")
        if not time_created:
            continue
        occurred_at = _to_utc_iso(str(time_created))
        if since_dt is not None:
            occurred_dt = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
            if occurred_dt < since_dt:
                continue

        log_source = str(raw.get("LogSource") or "").strip() or "System"
        events.append(
            SystemEvent(
                clientRecordId=deterministic_event_id(
                    log_source, event_code, occurred_at, provider
                ),
                occurredAt=occurred_at,
                logSource=log_source[:64],
                eventCode=event_code[:64],
                severity=severity,
                providerName=(provider or None) and provider[:160],
                summary=scrub_summary(str(raw.get("Message") or "")),
            )
        )

    events.sort(key=lambda event: event.occurredAt)
    return events


class EventsCollector:
    """Reads Windows events within the approved scope, scrubbed and dedup-safe."""

    def __init__(
        self,
        scope: EventScope,
        runner: Callable[[str], str] | None = None,
    ) -> None:
        self.scope = scope
        self._runner = runner or run_powershell

    def collect(self, since: str | None = None) -> list[SystemEvent]:
        if not self.scope.log_sources:
            return []
        script = build_script(self.scope, since=since)
        raw = self._runner(script)
        return parse_events(raw, self.scope, since=since)
