"""Fail-closed execution of exact, locally approved repair tasks."""

from datetime import datetime, timezone
from typing import Any, Callable

from tasks.repair_catalog import approved_action
from tasks.verifier import APPROVED_VERIFICATION_CHECKS, verify


def execute_task(
    task: dict[str, Any],
    *,
    catalog_lookup: Callable[[str], dict | None] = approved_action,
    verifier: Callable[[str, Any, Any], str | None] = verify,
) -> dict[str, Any] | None:
    """Return a contract result only for a complete matching approval tuple.

    The server-issued Agent task conveys the persisted approval. This local
    guard also requires every identifier and exact action/check keys before a
    callable can run. An absent catalog entry means no action is performed.
    """
    required = ("executionId", "proposalId", "approvalId", "actionKey", "verificationCheckKey")
    if any(not isinstance(task.get(key), str) or not task[key] for key in required):
        return None
    action = catalog_lookup(task["actionKey"])
    if not action or action.get("enabled") is not True:
        return None
    if task["verificationCheckKey"] != action.get("verificationCheckKey"):
        return None
    if task["verificationCheckKey"] not in APPROVED_VERIFICATION_CHECKS:
        return None
    execute = action.get("execute")
    capture = action.get("captureState")
    if not callable(execute) or not callable(capture):
        return None

    now = lambda: datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    executed_at = now()
    before: Any = {}
    after: Any = {}
    error = None
    execution_status = "succeeded"
    try:
        before = capture()
        execute()
        after = capture()
    except Exception as exc:  # noqa: BLE001 - sanitize and report action failure
        execution_status = "failed"
        error = f"{type(exc).__name__}: repair action failed"[:2000]
        try:
            after = capture()
        except Exception:  # noqa: BLE001
            after = {}

    try:
        verification_status = verifier(task["verificationCheckKey"], before, after)
    except Exception as exc:  # noqa: BLE001 - verifier failures are reported without leaking details
        verification_status = "failed"
        if error is None:
            error = f"{type(exc).__name__}: verification failed"[:2000]
    verification_performed = verification_status is not None
    result = {
        "proposalId": task["proposalId"],
        "approvalId": task["approvalId"],
        "actionKey": task["actionKey"],
        "executionStatus": execution_status,
        "executedAt": executed_at,
        "verification": {
            "performed": verification_performed,
            "status": verification_status or "failed",
            "beforeMetricsOrState": before,
            "afterMetricsOrState": after,
            "verifiedAt": now(),
        },
        "errorMessage": error if error else (None if verification_performed else "Approved verification check is unavailable."),
    }
    return result
