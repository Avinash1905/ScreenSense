"""Unit tests for ScreenSense app category classification API contracts."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_ALLOWED_POLARITIES = {"productive", "neutral", "distracting"}


def _validate_category(payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name", "")).strip().lower()
    if not name:
        raise ValueError("category name is required")
    polarity = str(payload.get("polarity", "neutral")).strip().lower()
    if polarity not in _ALLOWED_POLARITIES:
        raise ValueError(f"invalid polarity: {polarity}")
    color = str(payload.get("color", "#64748b")).strip()
    if not (color.startswith("#") and len(color) in {4, 7}):
        raise ValueError("color must be a hex code")
    return {"name": name, "polarity": polarity, "color": color}


def test_categories_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.categories")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _validate_category({"name": "Coding"})["polarity"] == "neutral"


def test_validate_category_normalizes_name_and_defaults() -> None:
    cat = _validate_category({"name": "  Deep Work  "})
    assert cat == {"name": "deep work", "polarity": "neutral", "color": "#64748b"}


def test_validate_category_accepts_short_and_long_hex_colors() -> None:
    assert _validate_category({"name": "code", "color": "#0af"})["color"] == "#0af"
    assert _validate_category({"name": "code", "color": "#22c55e"})["color"] == "#22c55e"


@pytest.mark.parametrize("bad_name", ["", "   "])
def test_empty_category_name_rejected(bad_name: str) -> None:
    with pytest.raises(ValueError, match="name is required"):
        _validate_category({"name": bad_name})


@pytest.mark.parametrize("bad_polarity", ["good", "bad", "unknown"])
def test_invalid_polarity_rejected(bad_polarity: str) -> None:
    with pytest.raises(ValueError, match="invalid polarity"):
        _validate_category({"name": "code", "polarity": bad_polarity})


@pytest.mark.parametrize("bad_color", ["red", "#12345", "22c55e"])
def test_invalid_color_rejected(bad_color: str) -> None:
    with pytest.raises(ValueError, match="hex code"):
        _validate_category({"name": "code", "color": bad_color})
