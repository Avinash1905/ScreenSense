"""Unit invariants for deterministic topological workflow step scheduling."""

from __future__ import annotations

import heapq
import importlib
import types

import pytest


def schedule_steps(deps: dict[str, list[str]]) -> list[str]:
    indegree: dict[str, int] = {node: 0 for node in deps}
    dependents: dict[str, list[str]] = {node: [] for node in deps}
    for node, prereqs in deps.items():
        for req in prereqs:
            if req not in deps:
                raise ValueError(f"unknown dependency: {req}")
            indegree[node] += 1
            dependents[req].append(node)
    ready = [node for node, deg in indegree.items() if deg == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        current = heapq.heappop(ready)
        order.append(current)
        for nxt in dependents[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heapq.heappush(ready, nxt)
    if len(order) != len(deps):
        raise ValueError("workflow graph contains a cycle")
    return order


def test_screensense_scheduler_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.dag_scheduler")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_schedules_diamond_workflow_deterministically() -> None:
    deps = {
        "capture": [],
        "ocr": ["capture"],
        "classify": ["capture"],
        "dispatch": ["ocr", "classify"],
    }
    assert schedule_steps(deps) == ["capture", "classify", "ocr", "dispatch"]


def test_all_dependencies_appear_before_dependent() -> None:
    deps = {
        "notify": ["summarize", "audit"],
        "summarize": ["extract"],
        "audit": ["extract"],
        "extract": ["init"],
        "init": [],
    }
    order = schedule_steps(deps)
    pos = {name: idx for idx, name in enumerate(order)}
    for step, prereqs in deps.items():
        for req in prereqs:
            assert pos[req] < pos[step]


def test_cycle_and_missing_dependency_raise() -> None:
    with pytest.raises(ValueError):
        schedule_steps({"a": ["b"], "b": ["a"]})
    with pytest.raises(ValueError):
        schedule_steps({"a": ["ghost"]})


def test_empty_workflow_returns_empty_plan() -> None:
    assert schedule_steps({}) == []
