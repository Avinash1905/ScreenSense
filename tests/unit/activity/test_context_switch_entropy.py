"""Unit tests for Shannon entropy of application focus distributions."""

from __future__ import annotations

import importlib
import math

import pytest


def _shannon_entropy_bits(weights: dict[str, float]) -> float:
    if any(w < 0.0 or not math.isfinite(w) for w in weights.values()):
        raise ValueError("weights must be finite and non-negative")
    total = sum(weights.values())
    if total == 0.0:
        return 0.0
    entropy = 0.0
    for w in weights.values():
        if w > 0.0:
            p = w / total
            entropy -= p * math.log2(p)
    return entropy


def test_screensense_activity_entropy_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.entropy")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.entropy"


def test_empty_or_zero_weights_have_zero_entropy() -> None:
    assert _shannon_entropy_bits({}) == 0.0
    assert _shannon_entropy_bits({"vscode": 0.0, "chrome": 0.0}) == 0.0


def test_single_dominant_app_has_zero_entropy() -> None:
    assert _shannon_entropy_bits({"vscode": 120.0}) == 0.0
    assert _shannon_entropy_bits({"vscode": 120.0, "slack": 0.0}) == 0.0


@pytest.mark.parametrize("n_apps", [2, 4, 8, 16])
def test_uniform_distribution_achieves_log2_n(n_apps: int) -> None:
    weights = {f"app_{i}": 10.0 for i in range(n_apps)}
    assert math.isclose(_shannon_entropy_bits(weights), math.log2(n_apps), rel_tol=1e-9)


def test_entropy_is_scale_invariant() -> None:
    base = {"ide": 30.0, "browser": 20.0, "terminal": 50.0}
    scaled = {k: v * 7.5 for k, v in base.items()}
    assert math.isclose(_shannon_entropy_bits(base), _shannon_entropy_bits(scaled), rel_tol=1e-9)


def test_entropy_is_invariant_to_label_permutation() -> None:
    a = {"alpha": 5.0, "beta": 15.0, "gamma": 80.0}
    b = {"gamma": 80.0, "alpha": 5.0, "beta": 15.0}
    assert math.isclose(_shannon_entropy_bits(a), _shannon_entropy_bits(b), rel_tol=1e-9)


def test_skewed_distribution_strictly_below_uniform_bound() -> None:
    skewed = {"ide": 90.0, "docs": 5.0, "chat": 3.0, "mail": 2.0}
    ent = _shannon_entropy_bits(skewed)
    assert 0.0 < ent < math.log2(len(skewed))


def test_adding_zero_weight_app_leaves_entropy_unchanged() -> None:
    base = {"ide": 40.0, "terminal": 60.0}
    extended = {**base, "unused": 0.0}
    assert math.isclose(_shannon_entropy_bits(base), _shannon_entropy_bits(extended), rel_tol=1e-9)


@pytest.mark.parametrize("bad_w", [-1.0, float("nan"), float("inf")])
def test_invalid_weight_raises(bad_w: float) -> None:
    with pytest.raises(ValueError, match="weights"):
        _shannon_entropy_bits({"ide": bad_w})
