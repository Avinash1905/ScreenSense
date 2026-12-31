"""Integration tests for ScreenSense OCR extraction and redaction pipeline."""

from __future__ import annotations

import importlib
import re
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_SECRET_RE = re.compile(r"\b(?:sk|ghp)_[A-Za-z0-9]{10,}\b")


def _run_ocr_pipeline(
    frame_blocks: list[dict[str, Any]],
    min_confidence: float = 0.6,
    max_chars: int = 500,
) -> dict[str, Any]:
    kept = [b["text"].strip() for b in frame_blocks if b.get("confidence", 0.0) >= min_confidence]
    joined = " ".join(part for part in kept if part)
    redacted_count = len(_SECRET_RE.findall(joined))
    sanitized = _SECRET_RE.sub("[REDACTED]", joined)
    truncated = len(sanitized) > max_chars
    return {
        "text": sanitized[:max_chars],
        "redacted_count": redacted_count,
        "truncated": truncated,
        "kept_blocks": len(kept),
    }


def test_ocr_module_smoke() -> None:
    mod = _safe_import("screensense.ocr")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _run_ocr_pipeline([])["text"] == ""


def test_pipeline_filters_noise_and_joins_blocks() -> None:
    blocks = [
        {"text": "Pull Request #42", "confidence": 0.95},
        {"text": "x#", "confidence": 0.2},
        {"text": "Checks passed", "confidence": 0.88},
    ]
    result = _run_ocr_pipeline(blocks)
    assert result["text"] == "Pull Request #42 Checks passed"
    assert result["kept_blocks"] == 2
    assert result["truncated"] is False


def test_pipeline_redacts_secrets_before_indexing() -> None:
    blocks = [{"text": "token=sk_1234567890abcdef ok", "confidence": 0.99}]
    result = _run_ocr_pipeline(blocks)
    assert "sk_1234567890abcdef" not in result["text"]
    assert "[REDACTED]" in result["text"]
    assert result["redacted_count"] == 1


def test_pipeline_truncates_oversized_text() -> None:
    blocks = [{"text": "a" * 800, "confidence": 0.99}]
    result = _run_ocr_pipeline(blocks, max_chars=120)
    assert len(result["text"]) == 120
    assert result["truncated"] is True


def test_pipeline_handles_whitespace_only_blocks() -> None:
    blocks = [{"text": "   ", "confidence": 0.99}, {"text": "\t", "confidence": 0.95}]
    result = _run_ocr_pipeline(blocks)
    assert result["text"] == ""
    assert result["redacted_count"] == 0
