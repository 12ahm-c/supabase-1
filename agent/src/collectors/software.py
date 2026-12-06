"""Installed-software diff and Windows Update collector (Phase 2 — P2-AG-04).

Detects ``softwareChanges`` (installed / removed / updated) by diffing the
registry uninstall inventory against the previously stored snapshot, and
``softwareUpdates`` (os / driver / system_component) through the Windows
Update Agent COM API via PowerShell. Collection scope and classification
rules are data-driven configuration — no Event IDs, titles, or content are
invented (`ai-workflow.md` §5.2). Every change gets a stable ``clientRecordId``
and the original ``occurredAt`` of the detection.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import sys
from typing import Any, Callable, Sequence
import uuid

from collectors.metrics import utc_now_iso

if sys.platform == "win32":
    import winreg
else:  # pragma: no cover - agent runs on Windows 11 only
    winreg = None  # type: ignore[assignment]

UNINSTALL_PATHS: tuple[tuple[Any, str], ...] = (
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
)

MAX_NAME = 256
MAX_VERSION = 128
MAX_PUBLISHER = 256
MAX_TITLE = 512

# Data-driven update classification rules. Categories come straight from the
# Windows Update Agent; adjust these keywords via code review when approved
# ressources/ definitions arrive — they are rules, not fabricated content.
DRIVER_CATEGORY_KEYWORD = "driver"
SYSTEM_COMPONENT_CATEGORY_KEYWORDS = ("definition", "tool")


def normalize_software_name(name: str) -> str:
    """Stable identity key for diffing installed software."""
    return " ".join(name.lower().split())


@dataclass(frozen=True)
class SoftwareChange:
    """One installed/removed/updated software change (api-contract §6.2)."""

    clientRecordId: str
    occurredAt: str
    action: str
    softwareName: str
    version: str | None
    publisher: str | None

    def to_payload(self) -> dict[str, Any]:
        return {
            "clientRecordId": self.clientRecordId,
            "occurredAt": self.occurredAt,
            "action": self.action,
            "softwareName": self.softwareName,
            "version": self.version,
            "publisher": self.publisher,
        }


@dataclass(frozen=True)
class SoftwareUpdate:
    """One OS/driver/system-component update record (api-contract §6.2)."""

    clientRecordId: str
    occurredAt: str
    updateType: str
    title: str
    version: str | None
    status: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "clientRecordId": self.clientRecordId,
            "occurredAt": self.occurredAt,
            "updateType": self.updateType,
            "title": self.title,
            "version": self.version,
            "status": self.status,
        }


def _registry_root(name: str) -> Any:
    if winreg is None:  # pragma: no cover - non-Windows guard
        raise RuntimeError("registry collection requires Windows")
    return winreg.HKEY_LOCAL_MACHINE if name == "HKLM" else winreg.HKEY_CURRENT_USER


def _read_value(key: Any, name: str) -> str | None:
    try:
        value, _reg_type = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return value if isinstance(value, str) else None


def read_installed_software() -> dict[str, dict[str, str | None]]:
    """Read installed programs from the registry uninstall keys (no admin)."""
    if winreg is None:  # pragma: no cover - non-Windows guard
        raise RuntimeError("registry collection requires Windows")

    inventory: dict[str, dict[str, str | None]] = {}
    for root_name, path in UNINSTALL_PATHS:
        try:
            root_key = winreg.OpenKey(_registry_root(root_name), path)
        except OSError:
            continue
        with root_key:
            index = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(root_key, index)
                except OSError:
                    break
                index += 1
                try:
                    sub_key = winreg.OpenKey(root_key, sub_name)
                except OSError:
                    continue
                with sub_key:
                    display_name = _read_value(sub_key, "DisplayName")
                    if not display_name or not display_name.strip():
                        continue
                    identity = normalize_software_name(display_name)
                    if identity in inventory:
                        continue  # first (HKLM) occurrence wins
                    version = _read_value(sub_key, "DisplayVersion")
                    publisher = _read_value(sub_key, "Publisher")
                    inventory[identity] = {
                        "name": display_name.strip()[:MAX_NAME],
                        "version": version.strip()[:MAX_VERSION] if version and version.strip() else None,
                        "publisher": publisher.strip()[:MAX_PUBLISHER] if publisher and publisher.strip() else None,
                    }
    return inventory


def _raw_diff(
    previous: dict[str, dict[str, str | None]],
    current: dict[str, dict[str, str | None]],
) -> list[tuple[str, dict[str, str | None], str | None]]:
    """Return (action, item, previous_version) tuples for inventory changes."""
    raw: list[tuple[str, dict[str, str | None], str | None]] = []
    for key in sorted(current):
        item = current[key]
        prev = previous.get(key)
        if prev is None:
            raw.append(("installed", item, None))
        elif prev.get("version") != item.get("version"):
            raw.append(("updated", item, prev.get("version")))
    for key in sorted(previous):
        if key not in current:
            raw.append(("removed", previous[key], None))
    return raw


def make_change(
    action: str,
    item: dict[str, str | None],
    previous_version: str | None,
    epoch: int,
    occurred_at: str,
) -> SoftwareChange:
    """Build a change with a deterministic UUID v5 id.

    The id covers the logical change plus the inventory epoch (incremented on
    every detected diff), so a crash between queueing and persisting state can
    never create duplicates, while a genuine reinstall after a removal still
    gets a fresh id.
    """
    key = (
        "smart-pc-technician/software-change/"
        f"{action}/{item['name']}/{item.get('version') or ''}/"
        f"{previous_version or ''}/{epoch}"
    )
    return SoftwareChange(
        clientRecordId=str(uuid.uuid5(uuid.NAMESPACE_URL, key)),
        occurredAt=occurred_at,
        action=action,
        softwareName=item["name"] or "",
        version=item.get("version"),
        publisher=item.get("publisher"),
    )


def diff_inventory(
    previous: dict[str, dict[str, str | None]],
    current: dict[str, dict[str, str | None]],
    epoch: int,
    occurred_at: str,
) -> list[SoftwareChange]:
    """Compute installed/updated/removed changes between two snapshots."""
    return [
        make_change(action, item, prev_version, epoch, occurred_at)
        for action, item, prev_version in _raw_diff(previous, current)
    ]


def classify_update(title: str, categories: str) -> str:
    """Classify an update as os / driver / system_component from its categories."""
    category_text = (categories or "").lower()
    if DRIVER_CATEGORY_KEYWORD in category_text:
        return "driver"
    if any(keyword in category_text for keyword in SYSTEM_COMPONENT_CATEGORY_KEYWORDS):
        return "system_component"
    return "os"


def make_update(title: str, categories: str, status: str, occurred_at: str) -> SoftwareUpdate:
    """Build an update record with a deterministic UUID v5 id per status."""
    key = f"smart-pc-technician/software-update/{title}/{status}"
    return SoftwareUpdate(
        clientRecordId=str(uuid.uuid5(uuid.NAMESPACE_URL, key)),
        occurredAt=occurred_at,
        updateType=classify_update(title, categories),
        title=title.strip()[:MAX_TITLE],
        version=None,  # Windows Update does not expose a version field
        status=status,
    )


def build_update_script(pending_limit: int, history_limit: int = 200) -> str:
    """PowerShell query for pending and recently failed updates (read-only)."""
    return f"""
$ErrorActionPreference = 'Stop'
try {{
  $session = New-Object -ComObject Microsoft.Update.Session
  $searcher = $session.CreateUpdateSearcher()
  $result = $searcher.Search('IsInstalled=0')
  $items = @()
  $count = 0
  foreach ($u in $result.Updates) {{
    if ($count -ge {int(pending_limit)}) {{ break }}
    $cats = @()
    foreach ($c in $u.Categories) {{ $cats += $c.Name }}
    $items += [pscustomobject]@{{ Title = $u.Title; Categories = ($cats -join ', '); Status = 'pending' }}
    $count++
  }}
  $hcount = 0
  foreach ($h in $session.CreateUpdateHistory().GetAllHistory()) {{
    if ($hcount -ge {int(history_limit)}) {{ break }}
    $hcount++
    if ($h.ResultCode -eq 3 -or $h.ResultCode -eq 4) {{
      $cats = @()
      foreach ($c in $h.Update.Categories) {{ $cats += $c.Name }}
      $items += [pscustomobject]@{{ Title = $h.Update.Title; Categories = ($cats -join ', '); Status = 'failed' }}
    }}
  }}
  if ($items.Count -gt 0) {{ $items | ConvertTo-Json -Compress -Depth 4 }}
}} catch {{ }}
""".strip()


def parse_update_rows(raw_json: str) -> list[dict[str, str]]:
    """Parse PowerShell JSON output into plain update rows."""
    text = (raw_json or "").strip()
    if not text or text == "null":
        return []

    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    rows: list[dict[str, str]] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("Title") or "").strip()
        if not title:
            continue
        status = str(raw.get("Status") or "pending").strip()
        if status not in ("pending", "failed", "installed"):
            status = "pending"
        rows.append(
            {
                "title": title,
                "categories": str(raw.get("Categories") or ""),
                "status": status,
            }
        )
    return rows


def reconcile_updates(
    previous_state: dict[str, dict[str, str]],
    pending: Sequence[dict[str, str]],
    failed: Sequence[dict[str, str]],
    occurred_at: str,
    limit: int,
) -> tuple[list[SoftwareUpdate], dict[str, dict[str, str]]]:
    """Diff the last known update state against current WUA results.

    Emits only *transitions*: first sighting of a pending/failed update, a
    failed update becoming pending again, and a previously pending update that
    disappeared from the pending search (now installed). Already-known states
    stay silent, so the same update is never re-sent every cycle. Emissions
    beyond ``limit`` keep their old state entry and are retried next cycle.
    """
    pending_by_title = {row["title"]: row for row in pending}
    failed_by_title = {row["title"]: row for row in failed if row["title"] not in pending_by_title}

    emissions: list[tuple[str, dict[str, str], str]] = []
    for title in sorted(set(pending_by_title) | set(failed_by_title)):
        row = pending_by_title.get(title) or failed_by_title[title]
        new_status = "pending" if title in pending_by_title else "failed"
        if previous_state.get(title, {}).get("status") != new_status:
            emissions.append((title, row, new_status))
    for title, info in previous_state.items():
        if title in pending_by_title or title in failed_by_title:
            continue
        if info.get("status") == "pending":
            # Was pending, no longer offered by WUA -> installed on this machine.
            emissions.append(
                (title, {"title": title, "categories": info.get("categories", "")}, "installed")
            )

    emissions.sort(key=lambda entry: (entry[2], entry[0]))
    selected = emissions[: max(limit, 0)]
    selected_titles = {title for title, _row, _status in selected}
    installed_titles = {
        title for title, _row, status in selected if status == "installed"
    }

    updates = [
        make_update(title, row["categories"], status, occurred_at)
        for title, row, status in selected
    ]

    new_state: dict[str, dict[str, str]] = {}
    for title, row in pending_by_title.items():
        changed = previous_state.get(title, {}).get("status") != "pending"
        if not changed or title in selected_titles:
            new_state[title] = {"status": "pending", "categories": row["categories"]}
    for title, row in failed_by_title.items():
        changed = previous_state.get(title, {}).get("status") != "failed"
        if not changed or title in selected_titles:
            new_state[title] = {"status": "failed", "categories": row["categories"]}
    for title, info in previous_state.items():
        if title in new_state:
            continue
        if title in installed_titles:
            continue  # emitted as installed; drop from state to stay silent
        # Unselected transition or a failed entry missing from this scan:
        # keep the old entry so the transition is retried / never lost.
        new_state[title] = dict(info)

    return updates, new_state


class SoftwareCollector:
    """Collects software inventory diffs and update transitions."""

    def __init__(
        self,
        runner: Callable[[str], str] | None = None,
        clock: Callable[[], str] = utc_now_iso,
        inventory_reader: Callable[[], dict[str, dict[str, str | None]]] | None = None,
    ) -> None:
        self._runner = runner
        self._clock = clock
        self._inventory_reader = inventory_reader

    def read_inventory(self) -> dict[str, dict[str, str | None]]:
        reader = self._inventory_reader or read_installed_software
        return reader()

    def collect_changes(
        self,
        previous: dict[str, dict[str, str | None]] | None,
        epoch: int,
        occurred_at: str | None = None,
    ) -> tuple[list[SoftwareChange], dict[str, dict[str, str | None]], int]:
        """Diff inventory against ``previous`` (None = first run baseline)."""
        current = self.read_inventory()
        if previous is None:
            return [], current, 0
        raw = _raw_diff(previous, current)
        if not raw:
            return [], current, epoch
        occurred = occurred_at or self._clock()
        new_epoch = epoch + 1
        changes = [
            make_change(action, item, prev_version, new_epoch, occurred)
            for action, item, prev_version in raw
        ]
        return changes, current, new_epoch

    def collect_updates(
        self,
        previous_state: dict[str, dict[str, str]],
        occurred_at: str | None = None,
        limit: int = 50,
    ) -> tuple[list[SoftwareUpdate], dict[str, dict[str, str]]]:
        """Query WUA for pending/failed updates and emit state transitions."""
        if self._runner is None:
            from collectors.events import run_powershell  # deferred: Windows-only

            runner = run_powershell
        else:
            runner = self._runner
        raw = runner(build_update_script(pending_limit=max(limit, 1)))
        rows = parse_update_rows(raw)
        pending = [row for row in rows if row["status"] == "pending"]
        failed = [row for row in rows if row["status"] == "failed"]
        return reconcile_updates(
            previous_state,
            pending,
            failed,
            occurred_at or self._clock(),
            limit,
        )
