"""ScreenSense HTTP API package.

All optional third-party dependencies (``fastapi``, ``pydantic``, ``httpx``,
``uvicorn``) are guarded so core utilities, schemas, and the lightweight app
container remain importable in minimal environments.
"""

from __future__ import annotations

from screensense.api.app import AppConfig, ScreenSenseState, create_app
from screensense.api.middleware import (
    DEFAULT_SECURITY_HEADERS,
    RateLimitExceeded,
    RequestContext,
    SlidingWindowRateLimiter,
    build_security_headers,
    generate_request_id,
)

__all__ = [
    "AppConfig",
    "DEFAULT_SECURITY_HEADERS",
    "RateLimitExceeded",
    "RequestContext",
    "ScreenSenseState",
    "SlidingWindowRateLimiter",
    "build_security_headers",
    "create_app",
    "generate_request_id",
]
