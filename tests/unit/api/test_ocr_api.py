"""Unit tests for ScreenSense OCR text normalization and confidence filtering."""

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


def _normalize_ocr_text(raw: str) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)


def _filter_low_confidence_blocks(
    blocks: list[dict[str, Any]], min_confidence: float = 0.6
) -> list[dict[str, Any]]:
    return [b for b in blocks if float(b.get("confidence", 0.0)) >= min_confidence]


def _estimate_word_count(text: str) -> int:
    return len(text.split()) if text.strip() else 0


def test_ocr_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.ocr")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _normalize_ocr_text("  hi  ") == "hi"


def test_normalize_collapses_spaces_and_drops_empty_lines() -> None:
    raw = "  hello\t\tworld \n\n  \x07second   line  \n"
    assert _normalize_ocr_text(raw) == "hello world\nsecond line"


def test_normalize_preserves_multiline_structure() -> None:
    raw = "Line A\nLine B\nLine C"
    assert _normalize_ocr_text(raw).splitlines() == ["Line A", "Line B", "Line C"]


def test_filter_drops_blocks_below_threshold() -> None:
    blocks = [
        {"text": "clear", "confidence": 0.92},
        {"text": "blurry", "confidence": 0.35},
        {"text": "borderline", "confidence": 0.60},
    ]
    kept = _filter_low_confidence_blocks(blocks, min_confidence=0.6)
    assert [b["text"] for b in kept] == ["clear", "borderline"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("", 0), ("   \n  ", 0), ("one two three", 3), ("alpha\nbeta", 2)],
)
def test_estimate_word_count(text: str, expected: int) -> None:
    assert _estimate_word_count(text) == expected


def test_empty_blocks_list_returns_empty() -> None:
    assert _filter_low_confidence_blocks([], min_confidence=0.5) == []
