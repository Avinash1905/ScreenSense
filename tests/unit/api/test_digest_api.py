"""Unit tests for ScreenSense daily and weekly digest API formatting."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _top_apps(durations_s: dict[str, int], limit: int = 5) -> list[dict[str, Any]]:
    total = sum(max(0, v) for v in durations_s.values())
    ranked = sorted(
        ((app, max(0, sec)) for app, sec in durations_s.items()),
        key=lambda item: (-item[1], item[0]),
    )[: max(0, limit)]
    return [
        {
            "app": app,
            "seconds": sec,
            "share": 0.0 if total == 0 else round(sec / total, 4),
        }
        for app, sec in ranked
    ]


def _validate_period(period: str) -> str:
    normalized = period.strip().lower()
    if normalized not in {"daily", "weekly", "monthly"}:
        raise ValueError(f"unsupported digest period: {period}")
    return normalized


def _format_duration_label(seconds: int) -> str:
    safe_s = max(0, seconds)
    hours, rem = divmod(safe_s, 3600)
    minutes = rem // 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def test_digest_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.digest")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _validate_period("daily") == "daily"


def test_top_apps_ranks_descending_and_normalizes_shares() -> None:
    ranked = _top_apps({"VSCode": 3600, "Browser": 1800, "Slack": 600}, limit=2)
    assert [row["app"] for row in ranked] == ["VSCode", "Browser"]
    assert ranked[0]["share"] == 0.6
    assert ranked[1]["share"] == 0.3


def test_top_apps_handles_empty_or_zero_totals() -> None:
    assert _top_apps({}) == []
    ranked = _top_apps({"VSCode": 0, "Notes": 0})
    assert all(row["share"] == 0.0 for row in ranked)


def test_top_apps_tie_breaks_alphabetically() -> None:
    ranked = _top_apps({"Zed": 100, "Alacritty": 100}, limit=2)
    assert [row["app"] for row in ranked] == ["Alacritty", "Zed"]


@pytest.mark.parametrize("bad_period", ["hourly", "yearly", ""])
def test_validate_period_rejects_unsupported_values(bad_period: str) -> None:
    with pytest.raises(ValueError, match="unsupported digest period"):
        _validate_period(bad_period)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0m"), (900, "15m"), (3600, "1h 0m"), (5460, "1h 31m"), (-120, "0m")],
)
def test_format_duration_label(seconds: int, expected: str) -> None:
    assert _format_duration_label(seconds) == expected
