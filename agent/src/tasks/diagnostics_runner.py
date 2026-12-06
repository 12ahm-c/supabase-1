"""Allow-listed diagnostic runner. Every check is read-only and bounded."""

from datetime import datetime, timezone
from typing import Any, Callable

from tasks.system_snapshot import collect_computer_snapshot


APPROVED_DIAGNOSTIC_CHECKS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "computer_snapshot": collect_computer_snapshot,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def run_task(task: dict[str, Any]) -> dict[str, Any]:
    """Run an exact allow-listed check or safely report it unavailable."""
    check_key = task.get("checkKey")
    runner = APPROVED_DIAGNOSTIC_CHECKS.get(check_key) if isinstance(check_key, str) else None
    if runner is None:
        return {"sessionId": task.get("sessionId", ""), "checkKey": check_key or "", "status": "unavailable", "observedAt": _now_iso(), "rawFindings": {}, "errorMessage": "Check is not present in the approved local catalog."}
    try:
        findings = runner(task.get("parameters") if isinstance(task.get("parameters"), dict) else {})
        if not isinstance(findings, dict):
            raise TypeError("check result must be an object")
        return {"sessionId": task["sessionId"], "checkKey": check_key, "status": "completed", "observedAt": _now_iso(), "rawFindings": findings, "errorMessage": None}
    except Exception as exc:  # noqa: BLE001
        return {"sessionId": task.get("sessionId", ""), "checkKey": check_key or "", "status": "failed", "observedAt": _now_iso(), "rawFindings": {}, "errorMessage": str(exc)[:2000]}
