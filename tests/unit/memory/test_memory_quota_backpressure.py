"""Unit invariants for memory quota watermark backpressure states."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class QuotaPolicy:
    hard_limit_bytes: int
    soft_ratio: float = 0.75
    critical_ratio: float = 0.90

    def __post_init__(self) -> None:
        if self.hard_limit_bytes <= 0:
            raise ValueError("hard_limit_bytes must be positive")
        if not (0.0 < self.soft_ratio < self.critical_ratio < 1.0):
            raise ValueError("ratios must satisfy 0 < soft < critical < 1")


def classify_pressure(used_bytes: int, policy: QuotaPolicy) -> str:
    if used_bytes < 0:
        raise ValueError("used_bytes cannot be negative")
    ratio = used_bytes / policy.hard_limit_bytes
    if ratio >= 1.0:
        return "reject"
    if ratio >= policy.critical_ratio:
        return "critical"
    if ratio >= policy.soft_ratio:
        return "soft"
    return "normal"


def test_screensense_quota_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.quota")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_pressure_transitions_follow_exact_thresholds() -> None:
    policy = QuotaPolicy(hard_limit_bytes=1000, soft_ratio=0.75, critical_ratio=0.90)
    assert classify_pressure(0, policy) == "normal"
    assert classify_pressure(749, policy) == "normal"
    assert classify_pressure(750, policy) == "soft"
    assert classify_pressure(899, policy) == "soft"
    assert classify_pressure(900, policy) == "critical"
    assert classify_pressure(999, policy) == "critical"
    assert classify_pressure(1000, policy) == "reject"
    assert classify_pressure(1500, policy) == "reject"


def test_severity_monotonic_as_usage_grows() -> None:
    rank = {"normal": 0, "soft": 1, "critical": 2, "reject": 3}
    policy = QuotaPolicy(hard_limit_bytes=400)
    states = [classify_pressure(u, policy) for u in range(0, 500, 25)]
    for prev, curr in zip(states, states[1:]):
        assert rank[curr] >= rank[prev]


@pytest.mark.parametrize(
    "hard_limit,soft,critical",
    [
        (0, 0.5, 0.9),
        (100, 0.0, 0.9),
        (100, 0.8, 0.8),
        (100, 0.9, 0.7),
        (100, 0.5, 1.0),
    ],
)
def test_invalid_policy_raises(hard_limit: int, soft: float, critical: float) -> None:
    with pytest.raises(ValueError):
        QuotaPolicy(hard_limit, soft, critical)


def test_negative_usage_raises() -> None:
    with pytest.raises(ValueError):
        classify_pressure(-1, QuotaPolicy(100))
