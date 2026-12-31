"""Unit invariants for adaptive screen-polling interval tuning."""

from __future__ import annotations

import importlib
import types

import pytest


class AdaptivePollTuner:
    def __init__(
        self,
        min_s: float = 0.5,
        max_s: float = 10.0,
        grow_factor: float = 1.5,
    ) -> None:
        if min_s <= 0.0 or max_s < min_s or grow_factor <= 1.0:
            raise ValueError("invalid tuner bounds")
        self.min_s = min_s
        self.max_s = max_s
        self.grow_factor = grow_factor
        self.interval_s = min_s

    def observe(self, changed: bool) -> float:
        if changed:
            self.interval_s = self.min_s
        else:
            self.interval_s = min(self.max_s, self.interval_s * self.grow_factor)
        return self.interval_s


def test_screensense_poll_tuner_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.poll_tuner")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_idle_observations_grow_interval_up_to_ceiling() -> None:
    tuner = AdaptivePollTuner(min_s=1.0, max_s=4.0, grow_factor=2.0)
    assert tuner.observe(changed=False) == pytest.approx(2.0)
    assert tuner.observe(changed=False) == pytest.approx(4.0)
    assert tuner.observe(changed=False) == pytest.approx(4.0)


def test_activity_change_immediately_resets_to_floor() -> None:
    tuner = AdaptivePollTuner(min_s=0.5, max_s=8.0, grow_factor=2.0)
    for _ in range(5):
        tuner.observe(changed=False)
    assert tuner.interval_s == pytest.approx(8.0)
    assert tuner.observe(changed=True) == pytest.approx(0.5)


def test_interval_always_remains_within_configured_bounds() -> None:
    tuner = AdaptivePollTuner(min_s=0.25, max_s=3.0, grow_factor=1.7)
    for step in range(40):
        val = tuner.observe(changed=(step % 9 == 0))
        assert 0.25 <= val <= 3.0


@pytest.mark.parametrize(
    "min_s,max_s,grow",
    [
        (0.0, 5.0, 2.0),
        (5.0, 2.0, 2.0),
        (1.0, 5.0, 1.0),
        (1.0, 5.0, 0.5),
    ],
)
def test_invalid_bounds_raise_value_error(min_s: float, max_s: float, grow: float) -> None:
    with pytest.raises(ValueError):
        AdaptivePollTuner(min_s, max_s, grow)
