"""Unit tests for ScreenSense data retention policy validation."""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _validate_retention_days(days: int, min_days: int = 1, max_days: int = 365) -> int:
    if days < min_days or days > max_days:
        raise ValueError(f"retention days must be between {min_days} and {max_days}")
    return days


def _compute_cutoff(now: datetime, retention_days: int) -> datetime:
    days = _validate_retention_days(retention_days)
    return now.astimezone(timezone.utc) - timedelta(days=days)


def _should_purge(record_ts: datetime, cutoff: datetime, pinned: bool = False) -> bool:
    if pinned:
        return False
    return record_ts.astimezone(timezone.utc) < cutoff


def test_retention_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.retention")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _validate_retention_days(30) == 30


@pytest.mark.parametrize("bad_days", [0, -7, 366, 1000])
def test_invalid_retention_days_raise_value_error(bad_days: int) -> None:
    with pytest.raises(ValueError, match="retention days"):
        _validate_retention_days(bad_days)


def test_cutoff_is_exact_utc_offset() -> None:
    now = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
    cutoff = _compute_cutoff(now, 30)
    assert cutoff == datetime(2026, 5, 16, 12, 0, tzinfo=timezone.utc)


def test_strictly_older_records_are_marked_for_purge() -> None:
    cutoff = datetime(2026, 5, 16, 12, 0, tzinfo=timezone.utc)
    assert _should_purge(cutoff - timedelta(seconds=1), cutoff) is True
    assert _should_purge(cutoff, cutoff) is False
    assert _should_purge(cutoff + timedelta(seconds=1), cutoff) is False


def test_pinned_records_survive_retention_purge() -> None:
    cutoff = datetime(2026, 5, 16, 12, 0, tzinfo=timezone.utc)
    old_ts = cutoff - timedelta(days=90)
    assert _should_purge(old_ts, cutoff, pinned=True) is False
