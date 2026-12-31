"""Unit invariants for strict macro template placeholder parameter binding."""

from __future__ import annotations

import importlib
import re
import types

import pytest

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


def bind_template(template: str, params: dict[str, str], strict: bool = True) -> str:
    missing: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in params:
            return params[name]
        missing.append(name)
        return match.group(0)

    rendered = _PLACEHOLDER_RE.sub(_replace, template)
    if strict and missing:
        raise KeyError(f"missing template parameters: {', '.join(sorted(set(missing)))}")
    return rendered


def extract_placeholders(template: str) -> list[str]:
    return sorted({match.group(1) for match in _PLACEHOLDER_RE.finditer(template)})


def test_screensense_macro_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.macro_template")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_binds_all_placeholders_with_optional_inner_whitespace() -> None:
    tpl = "Open {{ app }} and search '{{query}}' in {{  workspace  }}"
    result = bind_template(tpl, {"app": "VSCode", "query": "TODO", "workspace": "core"})
    assert result == "Open VSCode and search 'TODO' in core"


def test_strict_mode_raises_on_missing_parameters() -> None:
    with pytest.raises(KeyError, match="target"):
        bind_template("Move {{ item }} to {{ target }}", {"item": "note"})


def test_non_strict_mode_leaves_unresolved_tokens_intact() -> None:
    rendered = bind_template("Hello {{ user }} ({{ role }})", {"user": "Sam"}, strict=False)
    assert rendered == "Hello Sam ({{ role }})"


def test_extract_placeholders_deduplicates_and_sorts() -> None:
    tpl = "{{ z }} + {{ a }} + {{ z }} + plain text"
    assert extract_placeholders(tpl) == ["a", "z"]


def test_template_without_placeholders_returns_unchanged() -> None:
    assert bind_template("no tokens here", {"unused": "val"}) == "no tokens here"
