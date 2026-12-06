"""Agent-side allow-list for repairs, intentionally empty before Safety Gate."""

APPROVED_REPAIR_ACTIONS: dict[str, dict] = {}


def approved_action(action_key: str):
    action = APPROVED_REPAIR_ACTIONS.get(action_key)
    return action if action and action.get("enabled") is True else None
