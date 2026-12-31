"""Middleware helpers and optional ASGI middleware for the ScreenSense API."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, Mapping, MutableMapping, Optional

try:  # pragma: no cover - optional dependency
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response

    STARLETTE_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback when FastAPI/Starlette absent
    BaseHTTPMiddleware = object  # type: ignore[assignment,misc]
    Request = Any  # type: ignore[assignment,misc]
    JSONResponse = Any  # type: ignore[assignment,misc]
    Response = Any  # type: ignore[assignment,misc]
    STARLETTE_AVAILABLE = False

logger = logging.getLogger("screensense.api.middleware")

REQUEST_ID_HEADER = "X-Request-ID"
PROCESS_TIME_HEADER = "X-Process-Time-Ms"

DEFAULT_SECURITY_HEADERS: Dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class RateLimitExceeded(Exception):
    """Raised when a client exceeds the configured sliding-window rate limit."""

    def __init__(self, client_key: str, retry_after_seconds: float) -> None:
        self.client_key = client_key
        self.retry_after_seconds = max(0.0, retry_after_seconds)
        super().__init__(
            f"Rate limit exceeded for {client_key}; retry after {self.retry_after_seconds:.2f}s"
        )


@dataclass
class RequestContext:
    """Lightweight per-request metadata container."""

    request_id: str
    method: str
    path: str
    client_ip: str = "127.0.0.1"
    started_at: float = field(default_factory=time.perf_counter)
    headers: Dict[str, str] = field(default_factory=dict)

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.started_at) * 1000.0


def generate_request_id(incoming: Optional[str] = None) -> str:
    """Return a validated incoming request ID or mint a new UUID4 hex string."""
    if incoming:
        cleaned = incoming.strip()
        if 1 <= len(cleaned) <= 128 and all(ch.isalnum() or ch in "-_." for ch in cleaned):
            return cleaned
    return uuid.uuid4().hex


def build_security_headers(extra: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """Return a fresh copy of default security headers merged with overrides."""
    headers = dict(DEFAULT_SECURITY_HEADERS)
    if extra:
        headers.update(extra)
    return headers


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: float = 60.0) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_requests = max_requests
        self.window_seconds = float(window_seconds)
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, bucket: Deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def check(self, client_key: str, now: Optional[float] = None) -> bool:
        """Record a hit for ``client_key``; return True if allowed, False if throttled."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits.setdefault(client_key, deque())
            self._prune(bucket, ts)
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(ts)
            return True

    def check_or_raise(self, client_key: str, now: Optional[float] = None) -> None:
        """Record a hit or raise :class:`RateLimitExceeded`."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits.setdefault(client_key, deque())
            self._prune(bucket, ts)
            if len(bucket) >= self.max_requests:
                retry_after = self.window_seconds - (ts - bucket[0]) if bucket else self.window_seconds
                raise RateLimitExceeded(client_key, retry_after)
            bucket.append(ts)

    def remaining(self, client_key: str, now: Optional[float] = None) -> int:
        ts = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits.get(client_key)
            if not bucket:
                return self.max_requests
            self._prune(bucket, ts)
            return max(0, self.max_requests - len(bucket))

    def reset(self, client_key: Optional[str] = None) -> None:
        with self._lock:
            if client_key is None:
                self._hits.clear()
            else:
                self._hits.pop(client_key, None)


def apply_response_headers(
    headers: MutableMapping[str, str],
    context: RequestContext,
    extra: Optional[Mapping[str, str]] = None,
) -> MutableMapping[str, str]:
    """Attach correlation, timing, and security headers to a response mapping."""
    headers[REQUEST_ID_HEADER] = context.request_id
    headers[PROCESS_TIME_HEADER] = f"{context.elapsed_ms():.2f}"
    for key, value in build_security_headers(extra).items():
        headers.setdefault(key, value)
    return headers


def register_middlewares(
    app: Any,
    *,
    rate_limiter: Optional[SlidingWindowRateLimiter] = None,
    cors_origins: Optional[list[str]] = None,
) -> None:
    """Attach ScreenSense HTTP middlewares when FastAPI/Starlette is installed."""
    if not STARLETTE_AVAILABLE:
        logger.debug("Starlette not available; skipping ASGI middleware registration.")
        return

    try:  # pragma: no cover - optional dependency
        from fastapi.middleware.cors import CORSMiddleware

        if cors_origins:
            app.add_middleware(
                CORSMiddleware,
                allow_origins=cors_origins,
                allow_credentials=True,
                allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                allow_headers=["*"],
            )
    except ImportError:
        pass

    limiter = rate_limiter or SlidingWindowRateLimiter()

    class ScreenSenseContextMiddleware(BaseHTTPMiddleware):  # type: ignore[valid-type,misc]
        async def dispatch(self, request: Request, call_next: Callable[[Request], Any]) -> Response:
            req_id = generate_request_id(request.headers.get(REQUEST_ID_HEADER))
            client_ip = request.client.host if getattr(request, "client", None) else "127.0.0.1"
            ctx = RequestContext(
                request_id=req_id,
                method=request.method,
                path=request.url.path,
                client_ip=client_ip,
            )

            try:
                limiter.check_or_raise(client_ip)
            except RateLimitExceeded as exc:
                payload = {
                    "error": "rate_limit_exceeded",
                    "detail": str(exc),
                    "request_id": ctx.request_id,
                }
                resp = JSONResponse(status_code=429, content=payload)
                resp.headers["Retry-After"] = f"{exc.retry_after_seconds:.2f}"
                apply_response_headers(resp.headers, ctx)
                return resp

            request.state.request_context = ctx
            response = await call_next(request)
            apply_response_headers(response.headers, ctx)
            logger.info(
                "http_request method=%s path=%s status=%s duration_ms=%.2f request_id=%s",
                ctx.method,
                ctx.path,
                getattr(response, "status_code", -1),
                ctx.elapsed_ms(),
                ctx.request_id,
            )
            return response

    app.add_middleware(ScreenSenseContextMiddleware)
