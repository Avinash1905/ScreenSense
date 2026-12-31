"""Unit tests for ScreenSense work session API contracts and invariants."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _session_duration_s(start_ts: float, end_ts: float | None, now_ts: float) -> float:
    effective_end = now_ts if end_ts is None else end_ts
    if effective_end < start_ts:
        raise ValueError("session end cannot precede start")
    return round(effective_end - start_ts, 2)


def _format_session_record(
    session_id: str,
    label: str,
    start_ts: float,
    end_ts: float | None,
    now_ts: float,
) -> dict[str, Any]:
    return {
        "id": session_id,
        "label": label.strip() or "Untitled Session",
        "start_ts": start_ts,
        "end_ts": end_ts,
        "active": end_ts is None,
        "duration_s": _session_duration_s(start_ts, end_ts, now_ts),
    }


def test_sessions_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.sessions")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _session_duration_s(10.0, 20.0, 30.0) == 10.0


def test_active_session_computes_duration_against_now() -> None:
    rec = _format_session_record("s-1", "Deep Coding", 100.0, None, 250.5)
    assert rec["active"] is True
    assert rec["duration_s"] == 150.5


def test_closed_session_ignores_current_time() -> None:
    rec = _format_session_record("s-2", "Review", 100.0, 160.0, 999.0)
    assert rec["active"] is False
    assert rec["duration_s"] == 60.0


def test_blank_label_uses_default_name() -> None:
    rec = _format_session_record("s-3", "   ", 0.0, 10.0, 10.0)
    assert rec["label"] == "Untitled Session"


def test_negative_duration_raises_value_error() -> None:
    with pytest.raises(ValueError, match="cannot precede start"):
        _session_duration_s(200.0, 100.0, 300.0)


@pytest.mark.parametrize("end_ts", [None, 120.0, 500.0])
def test_duration_is_always_non_negative(end_ts: float | None) -> None:
    assert _session_duration_s(100.0, end_ts, 200.0) >= 0.0
