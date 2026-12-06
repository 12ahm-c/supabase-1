"""Unit tests for collectors/events.py — scope, scrubbing, dedup (P2-TST-02)."""

from __future__ import annotations

import json
import uuid

from collectors.events import (
    EventScope,
    EventsCollector,
    build_script,
    deterministic_event_id,
    parse_events,
    scrub_summary,
)

SCOPE = EventScope(
    log_sources=("System", "Application"),
    severities=("error", "critical"),
    event_codes=(),
    provider_names=(),
    max_events=50,
)

RAW_EVENTS = [
    {
        "LogSource": "System",
        "TimeCreated": "2026-12-04T11:46:12.0000000Z",
        "Id": 41,
        "ProviderName": "Microsoft-Windows-Kernel-Power",
        "Level": 1,
        "LevelDisplayName": "Critical",
        "Message": "The system has rebooted. C:\\Users\\john\\AppData\\debug.log contact john.doe@example.com",
    },
    {
        "LogSource": "Application",
        "TimeCreated": "2026-12-04T11:40:00.0000000Z",
        "Id": 1000,
        "ProviderName": "Application Error",
        "Level": 2,
        "LevelDisplayName": "Error",
        "Message": "Faulting app token dev_tok_abc123",
    },
    {
        "LogSource": "System",
        "TimeCreated": "2026-12-04T11:45:00.0000000Z",
        "Id": 7036,
        "ProviderName": "Service Control Manager",
        "Level": 4,
        "LevelDisplayName": "Information",
        "Message": "an informational event that must be filtered out",
    },
]


def test_scrub_summary_removes_sensitive_data():
    raw = (
        "Crash in C:\\Users\\john\\Documents\\report.docx "
        "sent to john.doe@example.com with Bearer abc.def.ghi "
        "code ABCD-1234 and dev_tok_secret_value"
    )
    cleaned = scrub_summary(raw)

    assert "john" not in cleaned
    assert "john.doe@example.com" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "ABCD-1234" not in cleaned
    assert "dev_tok_secret_value" not in cleaned
    assert "REDACTED" in cleaned


def test_scrub_summary_handles_empty_and_length():
    assert scrub_summary(None) != ""
    assert scrub_summary("   ") != ""
    assert len(scrub_summary("x" * 5000)) <= 2000


def test_parse_events_filters_by_severity_and_scrubs():
    events = parse_events(json.dumps(RAW_EVENTS), SCOPE)

    assert len(events) == 2  # info event filtered out
    assert {event.severity for event in events} == {"critical", "error"}
    assert events[0].occurredAt <= events[1].occurredAt  # chronological order

    critical = next(event for event in events if event.severity == "critical")
    assert "john" not in critical.summary
    assert "example.com" not in critical.summary
    assert "REDACTED" in critical.summary
    assert critical.eventCode == "41"
    assert critical.logSource == "System"
    assert critical.providerName == "Microsoft-Windows-Kernel-Power"


def test_parse_events_single_object_json():
    events = parse_events(json.dumps(RAW_EVENTS[0]), SCOPE)
    assert len(events) == 1


def test_parse_events_respects_code_and_provider_scope():
    code_scope = EventScope(
        log_sources=("System",),
        severities=("error", "critical"),
        event_codes=("41",),
        provider_names=(),
        max_events=10,
    )
    events = parse_events(json.dumps(RAW_EVENTS), code_scope)
    assert [event.eventCode for event in events] == ["41"]

    provider_scope = EventScope(
        log_sources=("System",),
        severities=("error", "critical"),
        event_codes=(),
        provider_names=("Application Error",),
        max_events=10,
    )
    events = parse_events(json.dumps(RAW_EVENTS), provider_scope)
    assert [event.providerName for event in events] == ["Application Error"]


def test_parse_events_since_cursor_filters_older_events():
    events = parse_events(json.dumps(RAW_EVENTS), SCOPE, since="2026-12-04T11:45:30.000Z")
    assert [event.eventCode for event in events] == ["41"]


def test_client_record_id_is_deterministic_uuid5():
    first = parse_events(json.dumps(RAW_EVENTS), SCOPE)
    second = parse_events(json.dumps(RAW_EVENTS), SCOPE)

    assert [e.clientRecordId for e in first] == [e.clientRecordId for e in second]
    parsed = uuid.UUID(first[0].clientRecordId)
    assert parsed.version == 5  # stable id => re-reads never duplicate

    expected = deterministic_event_id(
        first[0].logSource, first[0].eventCode, first[0].occurredAt, first[0].providerName
    )
    assert first[0].clientRecordId == expected


def test_build_script_is_scoped_and_read_only():
    script = build_script(SCOPE, since="2026-12-04T11:45:30.000Z")

    assert "Get-WinEvent" in script
    assert "'System'" in script and "'Application'" in script
    assert "$levels = @(1, 2)" in script  # critical + error only
    assert "StartTime" in script
    # No free-form / destructive commands.
    assert "Remove-" not in script and "Set-" not in script


def test_build_script_includes_configured_event_codes():
    scope = EventScope(
        log_sources=("System",),
        severities=("error",),
        event_codes=("41", "6008"),
        provider_names=(),
        max_events=5,
    )
    script = build_script(scope)
    assert "$ids = @(41, 6008)" in script
    assert "-MaxEvents 5" in script


def test_time_created_offset_normalized_to_utc():
    raw = dict(RAW_EVENTS[0], TimeCreated="2026-12-04T13:46:12.0000000+02:00")
    event = parse_events(json.dumps([raw]), SCOPE)[0]
    assert event.occurredAt == "2026-12-04T11:46:12.000Z"


def test_events_collector_uses_injected_runner():
    seen: dict[str, str] = {}

    def fake_runner(script: str) -> str:
        seen["script"] = script
        return json.dumps(RAW_EVENTS)

    collector = EventsCollector(SCOPE, runner=fake_runner)
    events = collector.collect(since=None)

    assert len(events) == 2
    assert "Get-WinEvent" in seen["script"]


def test_events_collector_empty_scope_returns_nothing():
    empty_scope = EventScope(
        log_sources=(), severities=(), event_codes=(), provider_names=(), max_events=10
    )
    collector = EventsCollector(empty_scope, runner=lambda _script: "[]")
    assert collector.collect() == []


def test_events_payload_matches_contract_shape():
    event = parse_events(json.dumps(RAW_EVENTS), SCOPE)[0]
    payload = event.to_payload()

    assert set(payload) == {
        "clientRecordId",
        "occurredAt",
        "logSource",
        "eventCode",
        "severity",
        "providerName",
        "summary",
    }
    assert payload["severity"] in ("info", "warning", "error", "critical")
    assert payload["occurredAt"].endswith("Z")
