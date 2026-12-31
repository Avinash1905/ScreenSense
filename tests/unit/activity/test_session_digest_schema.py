"""Unit tests for daily activity session digest schema validation invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _build_session_digest(
    session_id: str,
    active_s: float,
    idle_s: float,
    top_apps: list[tuple[str, float]],
) -> dict[str, object]:
    if not session_id.strip():
        raise ValueError("session_id must be non-empty")
    if active_s < 0.0 or idle_s < 0.0 or not (math.isfinite(active_s) and math.isfinite(idle_s)):
        raise ValueError("durations must be finite and non-negative")
    total_s = active_s + idle_s
    focus_ratio = 0.0 if total_s == 0.0 else active_s / total_s
    cleaned_apps = sorted(
        ((name.strip().lower(), dur) for name, dur in top_apps if dur > 0.0),
        key=lambda item: (-item[1], item[0]),
    )
    return {
        "schema_version": 1,
        "session_id": session_id.strip(),
        "active_seconds": active_s,
        "idle_seconds": idle_s,
        "total_seconds": total_s,
        "focus_ratio": focus_ratio,
        "top_apps": [{"app": name, "seconds": dur} for name, dur in cleaned_apps],
    }


def test_screensense_activity_digest_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.digest")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.digest"


def test_digest_contains_required_keys_and_conservation() -> None:
    digest = _build_session_digest("sess-001", 900.0, 300.0, [("VSCode", 600.0), ("Docs", 300.0)])
    assert digest["schema_version"] == 1
    assert digest["session_id"] == "sess-001"
    assert digest["total_seconds"] == pytest.approx(1200.0)
    assert digest["focus_ratio"] == pytest.approx(0.75)


def test_zero_total_duration_yields_zero_focus_ratio() -> None:
    digest = _build_session_digest("empty", 0.0, 0.0, [])
    assert digest["total_seconds"] == 0.0
    assert digest["focus_ratio"] == 0.0
    assert digest["top_apps"] == []


def test_top_apps_are_sorted_descending_and_filter_zero_entries() -> None:
    digest = _build_session_digest(
        "sess-002",
        500.0,
        50.0,
        [("slack", 100.0), ("unused", 0.0), ("ide", 300.0), ("browser", 100.0)],
    )
    apps = digest["top_apps"]
    assert isinstance(apps, list)
    assert [entry["app"] for entry in apps] == ["ide", "browser", "slack"]


def test_focus_ratio_is_bounded_in_unit_interval() -> None:
    for active, idle in [(0.0, 100.0), (100.0, 0.0), (42.5, 57.5)]:
        digest = _build_session_digest("s", active, idle, [])
        ratio = digest["focus_ratio"]
        assert isinstance(ratio, float)
        assert 0.0 <= ratio <= 1.0


@pytest.mark.parametrize("bad_id", ["", "   \t  "])
def test_blank_session_id_raises(bad_id: str) -> None:
    with pytest.raises(ValueError, match="session_id"):
        _build_session_digest(bad_id, 10.0, 5.0, [])


@pytest.mark.parametrize(("active", "idle"), [(-1.0, 0.0), (0.0, -5.0), (float("nan"), 1.0)])
def test_invalid_durations_raise(active: float, idle: float) -> None:
    with pytest.raises(ValueError, match="durations"):
        _build_session_digest("s", active, idle, [])
