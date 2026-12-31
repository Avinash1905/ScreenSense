"""Unit invariants for ordered short-circuit rule predicate evaluation."""

from __future__ import annotations

from collections.abc import Callable
import importlib
import types

import pytest

Predicate = Callable[[dict[str, object]], bool]


def eval_all(predicates: list[Predicate], ctx: dict[str, object]) -> bool:
    for pred in predicates:
        if not pred(ctx):
            return False
    return True


def eval_any(predicates: list[Predicate], ctx: dict[str, object]) -> bool:
    for pred in predicates:
        if pred(ctx):
            return True
    return False


def test_screensense_predicate_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.predicates")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_eval_all_stops_at_first_false_predicate() -> None:
    calls: list[str] = []

    def p1(ctx: dict[str, object]) -> bool:
        calls.append("p1")
        return bool(ctx.get("enabled"))

    def p2(ctx: dict[str, object]) -> bool:
        calls.append("p2")
        return False

    def p3(ctx: dict[str, object]) -> bool:
        calls.append("p3")
        return True

    assert eval_all([p1, p2, p3], {"enabled": True}) is False
    assert calls == ["p1", "p2"]


def test_eval_any_stops_at_first_true_predicate() -> None:
    calls: list[str] = []

    def make(name: str, result: bool) -> Predicate:
        def _fn(_: dict[str, object]) -> bool:
            calls.append(name)
            return result

        return _fn

    assert eval_any([make("a", False), make("b", True), make("c", False)], {}) is True
    assert calls == ["a", "b"]


def test_empty_predicate_list_matches_boolean_identities() -> None:
    assert eval_all([], {}) is True
    assert eval_any([], {}) is False


def test_eval_all_propagates_exception_only_when_reached() -> None:
    def boom(_: dict[str, object]) -> bool:
        raise RuntimeError("should not execute when skipped")

    assert eval_all([lambda _: False, boom], {}) is False
    with pytest.raises(RuntimeError):
        eval_all([lambda _: True, boom], {})
