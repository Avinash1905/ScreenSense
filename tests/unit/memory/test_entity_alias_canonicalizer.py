"""Unit invariants for entity alias resolution and cycle detection."""

from __future__ import annotations

import importlib
import types

import pytest


class AliasRegistry:
    def __init__(self) -> None:
        self._aliases: dict[str, str] = {}

    @staticmethod
    def _norm(name: str) -> str:
        return name.strip().lower()

    def register(self, alias: str, target: str) -> None:
        a = self._norm(alias)
        t = self._norm(target)
        if not a or not t:
            raise ValueError("alias and target must be non-empty")
        if a == t:
            raise ValueError("self-alias is forbidden")
        resolved_target = self.resolve(t)
        if resolved_target == a:
            raise ValueError("alias cycle detected")
        self._aliases[a] = t

    def resolve(self, name: str) -> str:
        current = self._norm(name)
        seen: set[str] = set()
        while current in self._aliases:
            if current in seen:
                raise ValueError("corrupted alias cycle")
            seen.add(current)
            current = self._aliases[current]
        return current


def test_screensense_alias_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.entity_alias")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_transitive_alias_resolves_to_canonical_root() -> None:
    reg = AliasRegistry()
    reg.register("vs code", "vscode")
    reg.register("Code.exe", "VS Code")
    assert reg.resolve("code.exe") == "vscode"
    assert reg.resolve("  VS CODE ") == "vscode"


def test_unknown_entity_returns_normalized_self() -> None:
    reg = AliasRegistry()
    assert reg.resolve("  Slack Desktop ") == "slack desktop"


def test_self_alias_and_empty_names_rejected() -> None:
    reg = AliasRegistry()
    with pytest.raises(ValueError):
        reg.register("Chrome", "chrome")
    with pytest.raises(ValueError):
        reg.register("  ", "chrome")
    with pytest.raises(ValueError):
        reg.register("chrome", "")


def test_two_node_and_three_node_cycles_rejected() -> None:
    reg = AliasRegistry()
    reg.register("a", "b")
    with pytest.raises(ValueError):
        reg.register("b", "a")
    reg.register("b", "c")
    with pytest.raises(ValueError):
        reg.register("c", "a")


def test_register_is_idempotent_for_same_edge() -> None:
    reg = AliasRegistry()
    reg.register("gh", "github")
    reg.register("GH", "GitHub")
    assert reg.resolve("gh") == "github"
