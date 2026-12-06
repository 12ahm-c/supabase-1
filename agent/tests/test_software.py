"""Unit tests for collectors/software.py — inventory diff & updates (P2-TST-02)."""

from __future__ import annotations

import json
import sys
import uuid

import pytest

from collectors.software import (
    SoftwareCollector,
    classify_update,
    diff_inventory,
    make_change,
    parse_update_rows,
    read_installed_software,
    reconcile_updates,
)

PREVIOUS = {
    "demo app": {"name": "Demo App", "version": "1.0.0", "publisher": "Demo Inc"},
    "old tool": {"name": "Old Tool", "version": "2.1", "publisher": None},
}

CURRENT = {
    "demo app": {"name": "Demo App", "version": "1.1.0", "publisher": "Demo Inc"},
    "new app": {"name": "New App", "version": "3.0", "publisher": "New Corp"},
}


def test_diff_inventory_detects_install_update_remove():
    changes = diff_inventory(PREVIOUS, CURRENT, epoch=3, occurred_at="2026-12-04T12:00:00.000Z")

    by_action = {change.action: change for change in changes}
    assert set(by_action) == {"installed", "updated", "removed"}
    assert by_action["installed"].softwareName == "New App"
    assert by_action["updated"].softwareName == "Demo App"
    assert by_action["updated"].version == "1.1.0"
    assert by_action["removed"].softwareName == "Old Tool"


def test_diff_inventory_no_changes_is_empty():
    assert diff_inventory(PREVIOUS, dict(PREVIOUS), epoch=1, occurred_at="2026-12-04T12:00:00.000Z") == []


def test_change_ids_are_deterministic_per_epoch_and_change():
    occurred = "2026-12-04T12:00:00.000Z"
    first = diff_inventory(PREVIOUS, CURRENT, epoch=3, occurred_at=occurred)
    second = diff_inventory(PREVIOUS, CURRENT, epoch=3, occurred_at=occurred)
    assert [c.clientRecordId for c in first] == [c.clientRecordId for c in second]

    # A later inventory epoch yields fresh ids (a genuine reinstall is new).
    later = diff_inventory(PREVIOUS, CURRENT, epoch=4, occurred_at=occurred)
    assert {c.clientRecordId for c in later} != {c.clientRecordId for c in first}

    parsed = uuid.UUID(first[0].clientRecordId)
    assert parsed.version == 5


def test_change_payload_matches_contract_shape():
    change = make_change(
        "installed",
        {"name": "New App", "version": "3.0", "publisher": "New Corp"},
        None,
        epoch=1,
        occurred_at="2026-12-04T12:00:00.000Z",
    )
    payload = change.to_payload()
    assert set(payload) == {
        "clientRecordId",
        "occurredAt",
        "action",
        "softwareName",
        "version",
        "publisher",
    }
    assert payload["action"] in ("installed", "removed", "updated")
    assert payload["occurredAt"].endswith("Z")


def test_collect_changes_first_run_is_baseline_only():
    collector = SoftwareCollector(
        inventory_reader=lambda: dict(CURRENT), clock=lambda: "2026-12-04T12:00:00.000Z"
    )
    changes, current, epoch = collector.collect_changes(previous=None, epoch=0)
    assert changes == []
    assert current == CURRENT
    assert epoch == 0

    # Second run against the baseline detects nothing new.
    changes, _current, epoch = collector.collect_changes(previous=current, epoch=epoch)
    assert changes == []
    assert epoch == 0


def test_collect_changes_detects_diff_and_increments_epoch():
    collector = SoftwareCollector(
        inventory_reader=lambda: dict(CURRENT), clock=lambda: "2026-12-04T12:05:00.000Z"
    )
    changes, current, epoch = collector.collect_changes(previous=PREVIOUS, epoch=0)
    assert len(changes) == 3
    assert epoch == 1
    assert all(change.occurredAt == "2026-12-04T12:05:00.000Z" for change in changes)


@pytest.mark.skipif(sys.platform != "win32", reason="reads the real Windows registry")
def test_read_installed_software_from_registry():
    inventory = read_installed_software()
    assert isinstance(inventory, dict)
    # The machine must have at least one uninstall entry with a name.
    assert len(inventory) >= 1
    first = next(iter(inventory.values()))
    assert first["name"]


def test_classify_update_from_categories():
    assert classify_update("NVIDIA Driver 566.14", "Drivers") == "driver"
    assert classify_update("Definition Update KB1", "Definition Updates") == "system_component"
    assert classify_update("2026-12 Cumulative Update for Windows 11", "Security Updates") == "os"


def test_parse_update_rows_handles_shapes():
    rows = parse_update_rows(
        json.dumps(
            [
                {"Title": "KB5001", "Categories": "Security Updates", "Status": "pending"},
                {"Title": "Driver X", "Categories": "Drivers", "Status": "nonsense"},
                {"Title": "", "Categories": "", "Status": "pending"},
            ]
        )
    )
    assert len(rows) == 2
    assert rows[1]["status"] == "pending"  # invalid status normalized

    assert parse_update_rows("") == []
    assert parse_update_rows("null") == []
    single = parse_update_rows(json.dumps({"Title": "KB1", "Status": "failed"}))
    assert single[0]["status"] == "failed"


def _pending(title, categories="Security Updates"):
    return {"title": title, "categories": categories, "status": "pending"}


def _failed(title, categories="Security Updates"):
    return {"title": title, "categories": categories, "status": "failed"}


def test_reconcile_updates_emits_transitions_once():
    occurred = "2026-12-04T12:00:00.000Z"

    # First sighting of a pending update -> emitted.
    updates, state = reconcile_updates({}, [_pending("KB1")], [], occurred, limit=50)
    assert [u.status for u in updates] == ["pending"]
    assert state["KB1"]["status"] == "pending"

    # Same state next cycle -> silent (no duplicate traffic).
    updates, state2 = reconcile_updates(state, [_pending("KB1")], [], occurred, limit=50)
    assert updates == []
    assert state2 == state

    # Pending update no longer offered -> installed transition emitted.
    updates, state3 = reconcile_updates(state2, [], [], occurred, limit=50)
    assert [u.status for u in updates] == ["installed"]
    assert "KB1" not in state3  # dropped so it never re-emits


def test_reconcile_updates_failed_and_reoffer():
    occurred = "2026-12-04T12:00:00.000Z"

    updates, state = reconcile_updates({}, [], [_failed("KB2")], occurred, limit=50)
    assert [u.status for u in updates] == ["failed"]

    # Failed update offered again -> pending transition emitted.
    updates, state2 = reconcile_updates(state, [_pending("KB2")], [], occurred, limit=50)
    assert [u.status for u in updates] == ["pending"]
    assert state2["KB2"]["status"] == "pending"


def test_reconcile_updates_limit_retries_next_cycle():
    occurred = "2026-12-04T12:00:00.000Z"
    pending = [_pending(f"KB{i}") for i in range(5)]

    updates, state = reconcile_updates({}, pending, [], occurred, limit=2)
    assert len(updates) == 2
    # Unselected transitions keep retrying until emitted.
    assert len(state) == 2

    updates2, state2 = reconcile_updates(state, pending, [], occurred, limit=2)
    assert len(updates2) == 2
    assert len(state2) == 4


def test_update_payload_and_deterministic_ids():
    occurred = "2026-12-04T12:00:00.000Z"
    first, _ = reconcile_updates({}, [_pending("KB1", "Drivers")], [], occurred, limit=50)
    second, _ = reconcile_updates({}, [_pending("KB1", "Drivers")], [], occurred, limit=50)

    assert first[0].clientRecordId == second[0].clientRecordId
    assert first[0].updateType == "driver"
    payload = first[0].to_payload()
    assert set(payload) == {
        "clientRecordId",
        "occurredAt",
        "updateType",
        "title",
        "version",
        "status",
    }
    assert payload["status"] in ("installed", "pending", "failed")


def test_software_collector_updates_flow_with_fake_runner():
    script_calls: list[str] = []

    def fake_runner(script: str) -> str:
        script_calls.append(script)
        return json.dumps(
            [{"Title": "KB5001", "Categories": "Security Updates", "Status": "pending"}]
        )

    collector = SoftwareCollector(runner=fake_runner, clock=lambda: "2026-12-04T12:00:00.000Z")
    updates, state = collector.collect_updates({}, limit=10)

    assert len(updates) == 1
    assert state["KB5001"]["status"] == "pending"
    assert "IsInstalled=0" in script_calls[0]

    # Second cycle stays silent.
    updates, _state = collector.collect_updates(state, limit=10)
    assert updates == []
