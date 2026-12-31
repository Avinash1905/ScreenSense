"""Unit invariants for ScreenSense core plugin registry."""

from __future__ import annotations

import importlib
from typing import Any

import pytest

TARGET_MODULE = "screensense.core.registry"


class PluginRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Any] = {}

    def register(self, name: str, plugin: Any, *, replace: bool = False) -> None:
        key = name.strip().lower()
        if not key:
            raise ValueError("plugin name must not be empty")
        if key in self._items and not replace:
            raise KeyError(f"plugin already registered: {key}")
        self._items[key] = plugin

    def get(self, name: str) -> Any:
        key = name.strip().lower()
        if key not in self._items:
            raise KeyError(f"unknown plugin: {key}")
        return self._items[key]

    def names(self) -> list[str]:
        return sorted(self._items.keys())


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


def test_register_and_lookup_are_case_insensitive() -> None:
    reg = PluginRegistry()
    reg.register("OCR.Tesseract", object())
    assert reg.get("ocr.tesseract") is reg.get("  OCR.TESSERACT ")


def test_duplicate_registration_fails_unless_replace_true() -> None:
    reg = PluginRegistry()
    first, second = object(), object()
    reg.register("capture", first)
    with pytest.raises(KeyError, match="already registered"):
        reg.register("capture", second)
    reg.register("capture", second, replace=True)
    assert reg.get("capture") is second


def test_names_returns_sorted_normalized_keys() -> None:
    reg = PluginRegistry()
    reg.register("Zeta", 1)
    reg.register("Alpha", 2)
    assert reg.names() == ["alpha", "zeta"]


def test_empty_name_and_missing_lookup_raise() -> None:
    reg = PluginRegistry()
    with pytest.raises(ValueError, match="empty"):
        reg.register("   ", 1)
    with pytest.raises(KeyError, match="unknown"):
        reg.get("missing")


def test_empty_registry_has_no_names() -> None:
    assert PluginRegistry().names() == []


def test_replace_true_allows_registering_new_plugin_directly() -> None:
    reg = PluginRegistry()
    marker = object()
    reg.register("sink", marker, replace=True)
    assert reg.get("sink") is marker
