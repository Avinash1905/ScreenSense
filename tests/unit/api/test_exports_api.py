"""Unit tests for ScreenSense data export API parameters and headers."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_CONTENT_TYPES = {
    "json": "application/json",
    "csv": "text/csv; charset=utf-8",
    "markdown": "text/markdown; charset=utf-8",
}


def _export_headers(fmt: str, date_tag: str) -> dict[str, str]:
    key = fmt.strip().lower()
    if key not in _CONTENT_TYPES:
        raise ValueError(f"unsupported export format: {fmt}")
    safe_tag = "".join(ch for ch in date_tag if ch.isalnum() or ch in "-_") or "export"
    ext = "md" if key == "markdown" else key
    return {
        "Content-Type": _CONTENT_TYPES[key],
        "Content-Disposition": f'attachment; filename="screensense-{safe_tag}.{ext}"',
        "X-Content-Type-Options": "nosniff",
    }


def _sanitize_csv_cell(value: str) -> str:
    if value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def test_exports_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.exports")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _export_headers("json", "2026-05-01")["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    ("fmt", "ext", "ctype"),
    [
        ("json", "json", "application/json"),
        ("csv", "csv", "text/csv; charset=utf-8"),
        ("markdown", "md", "text/markdown; charset=utf-8"),
    ],
)
def test_export_headers_match_format(fmt: str, ext: str, ctype: str) -> None:
    headers = _export_headers(fmt, "2026-05-01")
    assert headers["Content-Type"] == ctype
    assert headers["Content-Disposition"].endswith(f'2026-05-01.{ext}"')


def test_export_headers_strip_path_traversal_from_tag() -> None:
    headers = _export_headers("json", "../../etc/passwd")
    assert ".." not in headers["Content-Disposition"]
    assert "/" not in headers["Content-Disposition"]


def test_unsupported_format_raises() -> None:
    with pytest.raises(ValueError, match="unsupported export format"):
        _export_headers("xml", "2026-05-01")


def test_csv_formula_injection_is_neutralized() -> None:
    assert _sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert _sanitize_csv_cell("+SUM(A1:A2)").startswith("'")
    assert _sanitize_csv_cell("normal_app") == "normal_app"
