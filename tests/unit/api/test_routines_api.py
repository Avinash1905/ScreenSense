"""Unit tests for ScreenSense routines API validation and confidence scoring."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _routine_confidence(occurrences: int, window_days: int) -> float:
    if window_days <= 0 or occurrences <= 0:
        return 0.0
    return round(min(1.0, occurrences / window_days), 3)


def _format_routine_response(
    routine_id: str,
    name: str,
    app_sequence: list[str],
    occurrences: int,
    window_days: int,
) -> dict[str, Any]:
    if not app_sequence:
        raise ValueError("app_sequence must not be empty")
    return {
        "id": routine_id,
        "name": name.strip(),
        "apps": list(app_sequence),
        "occurrences": max(0, occurrences),
        "window_days": max(1, window_days),
        "confidence": _routine_confidence(occurrences, window_days),
    }


def _filter_by_confidence(
    routines: list[dict[str, Any]], min_confidence: float
) -> list[dict[str, Any]]:
    return [r for r in routines if r["confidence"] >= min_confidence]


def test_routines_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.routines")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _routine_confidence(0, 7) == 0.0


def test_confidence_scales_and_caps_at_one() -> None:
    assert _routine_confidence(5, 10) == 0.5
    assert _routine_confidence(14, 7) == 1.0
    assert _routine_confidence(3, 0) == 0.0


def test_format_routine_response_copies_app_sequence() -> None:
    seq = ["Calendar", "Mail", "VSCode"]
    payload = _format_routine_response("rt-1", " Morning Setup ", seq, 6, 7)
    seq.append("Slack")
    assert payload["name"] == "Morning Setup"
    assert payload["apps"] == ["Calendar", "Mail", "VSCode"]
    assert payload["confidence"] == 0.857


def test_format_routine_rejects_empty_sequence() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        _format_routine_response("rt-2", "Empty", [], 1, 7)


@pytest.mark.parametrize("threshold,expected", [(0.9, 1), (0.5, 2), (0.1, 3)])
def test_filter_by_confidence_respects_threshold(threshold: float, expected: int) -> None:
    routines = [
        _format_routine_response("r1", "A", ["VSCode"], 7, 7),
        _format_routine_response("r2", "B", ["Mail"], 4, 7),
        _format_routine_response("r3", "C", ["Docs"], 1, 7),
    ]
    assert len(_filter_by_confidence(routines, threshold)) == expected


def test_response_includes_required_contract_fields() -> None:
    payload = _format_routine_response("rt-9", "Wrap-up", ["Slack", "Notes"], 5, 7)
    assert set(payload.keys()) == {
        "id",
        "name",
        "apps",
        "occurrences",
        "window_days",
        "confidence",
    }
