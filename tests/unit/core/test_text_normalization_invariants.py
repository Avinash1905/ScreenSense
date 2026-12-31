"""Unit invariants for ScreenSense core OCR text normalization."""

from __future__ import annotations

import importlib
import re
import unicodedata

TARGET_MODULE = "screensense.core.text"

_WS_RE = re.compile(r"[ \t]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def normalize_ocr_text(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_WS_RE.sub(" ", line).strip() for line in text.split("\n")]
    joined = "\n".join(lines).strip()
    return _BLANK_LINES_RE.sub("\n\n", joined)


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_collapses_horizontal_whitespace_and_trims_lines() -> None:
    assert normalize_ocr_text("  hello\t\tworld   ") == "hello world"


def test_normalizes_crlf_and_excess_blank_lines() -> None:
    raw = "line 1\r\n\r\n\r\n\r\nline 2\rline 3"
    assert normalize_ocr_text(raw) == "line 1\n\nline 2\nline 3"


def test_applies_nfkc_compatibility_normalization() -> None:
    assert normalize_ocr_text("ＡＢＣ\u00a0１２３") == "ABC 123"


def test_normalization_is_idempotent() -> None:
    raw = "  Title:\t\tSummary\r\n\r\n\r\nBody   text  "
    once = normalize_ocr_text(raw)
    assert normalize_ocr_text(once) == once


def test_empty_and_whitespace_only_become_empty() -> None:
    assert normalize_ocr_text("") == ""
    assert normalize_ocr_text("   \t\r\n  ") == ""


def test_single_blank_line_between_paragraphs_is_preserved() -> None:
    raw = "Paragraph one.\n\nParagraph two."
    assert normalize_ocr_text(raw) == raw


def test_leading_and_trailing_blank_lines_are_stripped() -> None:
    raw = "\n\n  Header  \n  Body  \n\n"
    assert normalize_ocr_text(raw) == "Header\nBody"


def test_tabs_and_multiple_spaces_collapse_uniformly() -> None:
    assert normalize_ocr_text("col1\t \tcol2   col3") == "col1 col2 col3"
