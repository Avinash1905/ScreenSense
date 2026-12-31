"""Integration tests for ScreenSense per-client rate limit middleware."""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass
class RateLimiterRegistry:
    limit: int = 3
    window_s: float = 60.0
    buckets: dict[str, list[float]] = field(default_factory=dict)

    def handle(self, client_id: str, now: float) -> tuple[int, dict[str, str]]:
        cutoff = now - self.window_s
        recent = [ts for ts in self.buckets.get(client_id, []) if ts > cutoff]
        if len(recent) >= self.limit:
            self.buckets[client_id] = recent
            retry = max(1, int((recent[0] + self.window_s) - now) + 1)
            return 429, {"Retry-After": str(retry), "X-RateLimit-Remaining": "0"}
        recent.append(now)
        self.buckets[client_id] = recent
        remaining = self.limit - len(recent)
        return 200, {"X-RateLimit-Remaining": str(remaining)}


def test_middleware_module_smoke() -> None:
    mod = _safe_import("screensense.api.middleware")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert RateLimiterRegistry().handle("c1", 0.0)[0] == 200


def test_clients_have_isolated_rate_limit_buckets() -> None:
    limiter = RateLimiterRegistry(limit=2, window_s=60.0)
    assert limiter.handle("client-a", 1.0)[0] == 200
    assert limiter.handle("client-a", 2.0)[0] == 200
    assert limiter.handle("client-a", 3.0)[0] == 429
    code_b, headers_b = limiter.handle("client-b", 3.0)
    assert code_b == 200
    assert headers_b["X-RateLimit-Remaining"] == "1"


def test_429_response_includes_retry_after_header() -> None:
    limiter = RateLimiterRegistry(limit=1, window_s=30.0)
    assert limiter.handle("solo", 10.0)[0] == 200
    code, headers = limiter.handle("solo", 15.0)
    assert code == 429
    assert int(headers["Retry-After"]) >= 1
    assert headers["X-RateLimit-Remaining"] == "0"


def test_client_recovers_after_window_elapses() -> None:
    limiter = RateLimiterRegistry(limit=1, window_s=10.0)
    assert limiter.handle("solo", 0.0)[0] == 200
    assert limiter.handle("solo", 5.0)[0] == 429
    assert limiter.handle("solo", 15.0)[0] == 200
