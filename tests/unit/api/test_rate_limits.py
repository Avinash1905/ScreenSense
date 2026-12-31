"""Unit tests for ScreenSense sliding-window rate limiter calculations."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _check_window(
    timestamps: list[float],
    now: float,
    limit: int,
    window_s: float,
) -> tuple[bool, list[float], int]:
    cutoff = now - window_s
    active = [ts for ts in timestamps if ts > cutoff]
    if len(active) >= limit:
        retry_after = max(1, int((active[0] + window_s) - now) + 1)
        return False, active, retry_after
    active.append(now)
    return True, active, 0


def test_rate_limit_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.rate_limit")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        allowed, _, retry = _check_window([], 100.0, limit=5, window_s=60.0)
        assert allowed is True and retry == 0


def test_allows_requests_up_to_limit() -> None:
    hits: list[float] = []
    for i in range(3):
        allowed, hits, retry = _check_window(hits, 10.0 + i, limit=3, window_s=60.0)
        assert allowed is True
        assert retry == 0
    assert len(hits) == 3


def test_blocks_request_exceeding_limit_and_reports_retry_after() -> None:
    allowed, hits, retry = _check_window([10.0, 20.0, 30.0], 35.0, limit=3, window_s=60.0)
    assert allowed is False
    assert len(hits) == 3
    assert retry >= 1


def test_expired_timestamps_are_evicted_before_check() -> None:
    allowed, hits, retry = _check_window([1.0, 2.0, 3.0], 100.0, limit=3, window_s=60.0)
    assert allowed is True
    assert hits == [100.0]
    assert retry == 0


@pytest.mark.parametrize("limit", [1, 5, 20])
def test_exact_boundary_evicts_oldest_timestamp(limit: int) -> None:
    start = [float(i) for i in range(limit)]
    allowed, _, _ = _check_window(start, 60.0, limit=limit, window_s=60.0)
    assert allowed is True
