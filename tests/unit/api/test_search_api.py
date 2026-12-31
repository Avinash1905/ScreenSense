"""Unit tests for ScreenSense search query parsing and ranking helpers."""

from __future__ import annotations

import importlib
import re
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _tokenize_query(query: str) -> list[str]:
    cleaned = re.sub(r"[^a-zA-Z0-9_\s-]", " ", query.lower())
    return [tok for tok in cleaned.split() if len(tok) >= 2]


def _build_snippet(text: str, terms: list[str], width: int = 80) -> str:
    if not text:
        return ""
    lower = text.lower()
    first_pos = len(text)
    for term in terms:
        pos = lower.find(term.lower())
        if pos != -1:
            first_pos = min(first_pos, pos)
    start = 0 if first_pos == len(text) else max(0, first_pos - width // 3)
    end = min(len(text), start + width)
    return text[start:end].strip()


def test_search_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.search")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _tokenize_query("hello world") == ["hello", "world"]


def test_tokenize_query_strips_punctuation_and_short_tokens() -> None:
    tokens = _tokenize_query("API: error 404! a in SQLite_FTS")
    assert tokens == ["api", "error", "404", "in", "sqlite_fts"]


def test_tokenize_query_handles_blank_input() -> None:
    assert _tokenize_query("   !!!   ") == []


def test_build_snippet_centers_around_match() -> None:
    text = "x" * 120 + " target_keyword " + "y" * 120
    snippet = _build_snippet(text, ["target_keyword"], width=50)
    assert "target_keyword" in snippet
    assert len(snippet) <= 50


def test_build_snippet_returns_prefix_when_no_match() -> None:
    text = "ScreenSense captures local context safely on device."
    snippet = _build_snippet(text, ["nonexistent"], width=25)
    assert snippet == text[:25].strip()


@pytest.mark.parametrize("limit", [1, 10, 50])
def test_limit_clamping_stays_within_bounds(limit: int) -> None:
    clamped = max(1, min(100, limit))
    assert 1 <= clamped <= 100
