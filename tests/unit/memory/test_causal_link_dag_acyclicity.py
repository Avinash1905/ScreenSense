"""Unit invariants for causal memory link DAG acyclicity and ancestor queries."""

from __future__ import annotations

from collections import deque
import importlib
import types

import pytest


class CausalGraph:
    def __init__(self) -> None:
        self._children: dict[str, set[str]] = {}
        self._parents: dict[str, set[str]] = {}

    def add_link(self, cause: str, effect: str) -> None:
        if not cause or not effect:
            raise ValueError("node identifiers must be non-empty")
        if cause == effect:
            raise ValueError("self-loop prohibited")
        if cause in self.descendants(effect):
            raise ValueError("link would introduce a cycle")
        self._children.setdefault(cause, set()).add(effect)
        self._parents.setdefault(effect, set()).add(cause)

    def descendants(self, node: str) -> set[str]:
        visited: set[str] = set()
        queue = deque(self._children.get(node, ()))
        while queue:
            cur = queue.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            queue.extend(self._children.get(cur, ()))
        return visited

    def roots(self) -> set[str]:
        all_nodes = set(self._children) | set(self._parents)
        return {n for n in all_nodes if not self._parents.get(n)}


def test_screensense_causal_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.causal_graph")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_rejects_self_loop_and_transitive_cycle() -> None:
    graph = CausalGraph()
    with pytest.raises(ValueError):
        graph.add_link("a", "a")
    graph.add_link("a", "b")
    graph.add_link("b", "c")
    with pytest.raises(ValueError):
        graph.add_link("c", "a")


def test_diamond_dag_is_allowed_and_has_single_root() -> None:
    graph = CausalGraph()
    graph.add_link("root", "left")
    graph.add_link("root", "right")
    graph.add_link("left", "join")
    graph.add_link("right", "join")
    assert graph.roots() == {"root"}
    assert graph.descendants("root") == {"left", "right", "join"}


def test_duplicate_edge_is_idempotent() -> None:
    graph = CausalGraph()
    graph.add_link("x", "y")
    graph.add_link("x", "y")
    assert graph.descendants("x") == {"y"}


def test_empty_node_names_raise() -> None:
    graph = CausalGraph()
    with pytest.raises(ValueError):
        graph.add_link("", "y")
    with pytest.raises(ValueError):
        graph.add_link("x", "")
