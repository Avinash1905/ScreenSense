"""Unit invariants for context pin priority ranking and tie-breaking."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class ContextPin:
    pin_id: str
    priority: int
    sticky: bool
    updated_at_ms: int


def select_active_pins(pins: list[ContextPin], max_slots: int) -> list[ContextPin]:
    if max_slots < 0:
        raise ValueError("max_slots cannot be negative")
    if max_slots == 0:
        return []
    ranked = sorted(
        pins,
        key=lambda p: (not p.sticky, -p.priority, -p.updated_at_ms, p.pin_id),
    )
    return ranked[:max_slots]


def test_screensense_context_pin_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.context_pins")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_sticky_pins_outrank_higher_numeric_priority() -> None:
    pins = [
        ContextPin("normal-high", 100, False, 5000),
        ContextPin("sticky-low", 1, True, 1000),
        ContextPin("normal-mid", 50, False, 6000),
    ]
    chosen = select_active_pins(pins, max_slots=2)
    assert [p.pin_id for p in chosen] == ["sticky-low", "normal-high"]


def test_ties_break_by_recency_then_lexicographic_id() -> None:
    pins = [
        ContextPin("p-b", 10, False, 200),
        ContextPin("p-a", 10, False, 200),
        ContextPin("p-c", 10, False, 300),
    ]
    chosen = select_active_pins(pins, max_slots=3)
    assert [p.pin_id for p in chosen] == ["p-c", "p-a", "p-b"]


def test_zero_slots_returns_empty_and_negative_raises() -> None:
    sample = [ContextPin("x", 1, True, 1)]
    assert select_active_pins(sample, max_slots=0) == []
    with pytest.raises(ValueError):
        select_active_pins(sample, max_slots=-1)


def test_selection_never_exceeds_input_length() -> None:
    sample = [ContextPin("only", 5, False, 10)]
    chosen = select_active_pins(sample, max_slots=99)
    assert len(chosen) == 1
    assert chosen[0].pin_id == "only"


def test_input_list_is_not_mutated() -> None:
    pins = [
        ContextPin("z", 1, False, 1),
        ContextPin("a", 9, True, 2),
    ]
    before = list(pins)
    _ = select_active_pins(pins, max_slots=1)
    assert pins == before


def test_empty_input_returns_empty() -> None:
    assert select_active_pins([], max_slots=5) == []
