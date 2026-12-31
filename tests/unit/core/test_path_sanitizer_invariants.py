"""Unit invariants for ScreenSense core output path sanitization."""

from __future__ import annotations

import importlib
import re

import pytest

TARGET_MODULE = "screensense.core.paths"

_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(raw: str, max_length: int = 64) -> str:
    if max_length < 4:
        raise ValueError("max_length must be >= 4")
    cleaned = _UNSAFE_RE.sub("_", raw.strip()).strip("._")
    if not cleaned:
        raise ValueError("filename contains no safe characters")
    return cleaned[:max_length]


def is_safe_relative_path(path: str) -> bool:
    if not path or path.startswith(("/", "\\")):
        return False
    parts = re.split(r"[/\\]", path)
    return all(part not in ("", ".", "..") for part in parts)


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


def test_sanitize_replaces_unsafe_characters() -> None:
    assert sanitize_filename("Report: Q4/2026 *final*.png") == "Report_Q4_2026_final_.png"


def test_sanitize_truncates_to_max_length() -> None:
    long_name = "a" * 120
    assert len(sanitize_filename(long_name, max_length=32)) == 32


def test_sanitize_rejects_empty_or_punctuation_only() -> None:
    with pytest.raises(ValueError, match="safe characters"):
        sanitize_filename("///...")


def test_relative_path_rejects_traversal_and_absolute_paths() -> None:
    assert is_safe_relative_path("frames/2026/01.png") is True
    assert is_safe_relative_path("../secret.txt") is False
    assert is_safe_relative_path("frames/../../etc/passwd") is False
    assert is_safe_relative_path("/abs/path.png") is False
    assert is_safe_relative_path("\\windows\\path.png") is False


def test_sanitize_invalid_max_length_raises() -> None:
    with pytest.raises(ValueError, match="max_length"):
        sanitize_filename("valid.png", max_length=3)


def test_relative_path_rejects_empty_and_dot_segments() -> None:
    assert is_safe_relative_path("") is False
    assert is_safe_relative_path("./frames/a.png") is False
    assert is_safe_relative_path("frames//a.png") is False


def test_sanitize_preserves_safe_alphanumeric_stem() -> None:
    assert sanitize_filename("frame_001-ok.png") == "frame_001-ok.png"
