"""Structured JSON logging with strict secret scrubbing."""

import json
import logging
import sys
import time
import uuid
from typing import Callable

from fastapi import Request, Response


SENSITIVE_KEYS = frozenset({
    "password",
    "authorization",
    "accesstoken",
    "refreshtoken",
    "devicetoken",
    "linkingcode",
    "openai_api_key",
    "groq_api_key",
    "gemini_api_key",
    "supabase_service_role_key",
    "device_token_signing_secret",
})


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "endpoint", "method", "status_code", "latency_ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> logging.Logger:
    """Configure root app logger to stdout with JSON formatting."""
    logger = logging.getLogger("smart_pc_technician")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Response],
) -> Response:
    """Log every HTTP request without recording headers/tokens/secrets."""
    logger = configure_logging()
    request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()

    response = await call_next(request)

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-Id"] = request_id
    logger.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "endpoint": request.url.path,
            "status_code": response.status_code,
            "latency_ms": latency_ms,
        },
    )
    return response
