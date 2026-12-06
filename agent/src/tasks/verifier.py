"""Allow-listed post-action verification checks; no checks are approved yet."""

from typing import Any, Callable


APPROVED_VERIFICATION_CHECKS: dict[str, Callable[[Any, Any], str]] = {}


def verify(check_key: str, before: Any, after: Any) -> str | None:
    """Run an exact approved verifier and return its documented outcome."""
    check = APPROVED_VERIFICATION_CHECKS.get(check_key)
    if check is None:
        return None
    outcome = check(before, after)
    if outcome not in {"improved", "unchanged", "worsened", "failed"}:
        return "failed"
    return outcome
