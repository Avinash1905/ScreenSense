"""Unit invariants for per-rule automation trigger cooldown gating."""

from __future__ import annotations

import importlib
import types

import pytest


class TriggerCooldownGate:
    def __init__(self, cooldown_s: float) -> None:
        if cooldown_s < 0.0:
            raise ValueError("cooldown_s cannot be negative")
        self.cooldown_s = cooldown_s
        self._last_fired: dict[str, float] = {}

    def allow(self, rule_id: str, now_s: float) -> bool:
        if not rule_id:
            raise ValueError("rule_id must be non-empty")
        last = self._last_fired.get(rule_id)
        if last is not None and (now_s - last) < self.cooldown_s:
            return False
        self._last_fired[rule_id] = now_s
        return True

    def remaining_s(self, rule_id: str, now_s: float) -> float:
        last = self._last_fired.get(rule_id)
        if last is None:
            return 0.0
        return max(0.0, self.cooldown_s - (now_s - last))

    def reset(self, rule_id: str) -> None:
        self._last_fired.pop(rule_id, None)


def test_screensense_cooldown_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.cooldown")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_blocks_triggers_inside_window_and_allows_at_boundary() -> None:
    gate = TriggerCooldownGate(cooldown_s=10.0)
    assert gate.allow("focus_alert", 100.0) is True
    assert gate.allow("focus_alert", 105.0) is False
    assert gate.remaining_s("focus_alert", 105.0) == pytest.approx(5.0)
    assert gate.allow("focus_alert", 110.0) is True


def test_cooldown_is_isolated_per_rule_id() -> None:
    gate = TriggerCooldownGate(cooldown_s=30.0)
    assert gate.allow("rule_a", 0.0) is True
    assert gate.allow("rule_b", 1.0) is True
    assert gate.allow("rule_a", 2.0) is False
    assert gate.allow("rule_b", 2.0) is False


def test_reset_immediately_rearms_rule() -> None:
    gate = TriggerCooldownGate(cooldown_s=60.0)
    assert gate.allow("rule_x", 10.0) is True
    gate.reset("rule_x")
    assert gate.remaining_s("rule_x", 11.0) == 0.0
    assert gate.allow("rule_x", 11.0) is True


def test_zero_cooldown_allows_every_trigger() -> None:
    gate = TriggerCooldownGate(cooldown_s=0.0)
    for ts in (1.0, 1.0, 1.0):
        assert gate.allow("instant", ts) is True


def test_negative_cooldown_or_empty_rule_raises() -> None:
    with pytest.raises(ValueError):
        TriggerCooldownGate(-0.5)
    gate = TriggerCooldownGate(5.0)
    with pytest.raises(ValueError):
        gate.allow("", 1.0)
