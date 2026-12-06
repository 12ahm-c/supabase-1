"""Standard API response envelope helpers matching docs/api-contract.md §1.3."""

from typing import Any


def success_response(data: Any, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build standard success envelope."""
    return {
        "success": True,
        "data": data,
        "error": None,
        "meta": meta,
    }


def error_response(
    code: str,
    message: str,
    fields: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build standard error envelope."""
    error_payload: dict[str, Any] = {
        "code": code,
        "message": message,
    }
    if fields is not None:
        error_payload["fields"] = fields
    return {
        "success": False,
        "data": None,
        "error": error_payload,
        "meta": None,
    }
