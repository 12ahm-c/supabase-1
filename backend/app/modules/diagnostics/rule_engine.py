"""Deterministic, content-gated diagnostic rules."""

from app.modules.diagnostics.check_catalog import APPROVED_CHECKS


def checks_for_evidence(_events: list[dict], _metrics: dict | None) -> list[dict]:
    """Return only catalogued checks selected by approved rules.

    No approved rules are currently supplied, so the result intentionally stays
    empty. User text and model output are never used as executable rule names.
    """
    return [check for check in APPROVED_CHECKS.values() if check.get("enabled") is True]
