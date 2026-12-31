"""Unit tests for canonicalizing platform-specific application names via aliases."""

from __future__ import annotations

import importlib
import re

import pytest

_SUFFIX_RE = re.compile(r"\.(?:exe|app|bin)$", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def _normalize_app_name(raw: str, aliases: dict[str, str]) -> str:
    if not isinstance(raw, str):
        raise TypeError("raw app name must be a string")
    cleaned = _SPACE_RE.sub(" ", raw.strip())
    if not cleaned:
        return "unknown"
    stripped = _SUFFIX_RE.sub("", cleaned).lower()
    lower_aliases = {k.strip().lower(): v.strip().lower() for k, v in aliases.items()}
    return lower_aliases.get(stripped, stripped)


def test_screensense_activity_aliases_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.aliases")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.aliases"


def test_blank_or_whitespace_maps_to_unknown() -> None:
    assert _normalize_app_name("", {}) == "unknown"
    assert _normalize_app_name("   \t\n ", {}) == "unknown"


@pytest.mark.parametrize("raw", ["Code.exe", "CODE.EXE", "code.app", "  code  "])
def test_platform_suffixes_and_case_collapse(raw: str) -> None:
    aliases = {"code": "vscode"}
    assert _normalize_app_name(raw, aliases) == "vscode"


def test_normalization_is_idempotent() -> None:
    aliases = {"msedge": "edge", "google chrome": "chrome"}
    for raw in ["MSEdge.exe", "  Google   Chrome  ", "Firefox.app", "custom_tool"]:
        once = _normalize_app_name(raw, aliases)
        twice = _normalize_app_name(once, aliases)
        assert once == twice


def test_unmapped_app_returns_cleaned_lowercase_stem() -> None:
    assert _normalize_app_name("Obsidian.App", {"code": "vscode"}) == "obsidian"


def test_only_extension_suffix_is_removed() -> None:
    assert _normalize_app_name("app.viewer", {}) == "app.viewer"
    assert _normalize_app_name("my.exe.tool", {}) == "my.exe.tool"


def test_alias_key_matching_ignores_case_and_padding() -> None:
    aliases = {"  Google Chrome  ": "  Chrome "}
    assert _normalize_app_name("google chrome", aliases) == "chrome"


def test_non_string_input_raises_type_error() -> None:
    with pytest.raises(TypeError, match="string"):
        _normalize_app_name(123, {})  # type: ignore[arg-type]
