"""Approved, read-only diagnostic data collection checks.

This catalog contains only an evidence-gathering snapshot, not business rules,
health thresholds, or repair actions. Keep findings descriptive and let the AI
explain measurements without declaring them abnormal absent approved criteria.
"""

APPROVED_CHECKS: dict[str, dict] = {
    "computer_snapshot": {
        "checkKey": "computer_snapshot",
        "enabled": True,
        "parameters": {},
        "description": "Collect current CPU, memory, storage, uptime, battery availability, and a bounded process resource sample.",
    },
}
