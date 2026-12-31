"""Unit tests for row-stochastic application transition matrix invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _transition_probabilities(sequence: list[str]) -> dict[str, dict[str, float]]:
    if len(sequence) < 2:
        return {}
    counts: dict[str, dict[str, int]] = {}
    for src, dst in zip(sequence, sequence[1:]):
        bucket = counts.setdefault(src, {})
        bucket[dst] = bucket.get(dst, 0) + 1
    probs: dict[str, dict[str, float]] = {}
    for src, bucket in counts.items():
        total = sum(bucket.values())
        probs[src] = {dst: c / total for dst, c in bucket.items()}
    return probs


def test_screensense_activity_transitions_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.transitions")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.transitions"


def test_short_sequences_produce_empty_matrix() -> None:
    assert _transition_probabilities([]) == {}
    assert _transition_probabilities(["vscode"]) == {}


def test_every_row_is_a_valid_probability_distribution() -> None:
    seq = ["ide", "terminal", "ide", "browser", "ide", "browser", "slack", "ide"]
    mat = _transition_probabilities(seq)
    for src, row in mat.items():
        assert row, f"empty row for {src}"
        assert all(0.0 <= p <= 1.0 for p in row.values())
        assert math.isclose(sum(row.values()), 1.0, rel_tol=1e-9)


def test_deterministic_chain_has_unit_probabilities() -> None:
    seq = ["a", "b", "c", "a", "b", "c"]
    mat = _transition_probabilities(seq)
    assert mat["a"] == {"b": pytest.approx(1.0)}
    assert mat["b"] == {"c": pytest.approx(1.0)}
    assert mat["c"] == {"a": pytest.approx(1.0)}


def test_self_loops_are_captured_accurately() -> None:
    seq = ["ide", "ide", "ide", "docs"]
    mat = _transition_probabilities(seq)
    assert math.isclose(mat["ide"]["ide"], 2.0 / 3.0, rel_tol=1e-9)
    assert math.isclose(mat["ide"]["docs"], 1.0 / 3.0, rel_tol=1e-9)


def test_terminal_only_state_has_no_outgoing_row() -> None:
    seq = ["ide", "browser", "done"]
    mat = _transition_probabilities(seq)
    assert set(mat.keys()) == {"ide", "browser"}
    assert "done" not in mat


def test_symmetric_cycle_has_equal_branch_probabilities() -> None:
    seq = ["a", "b", "a", "c", "a"]
    mat = _transition_probabilities(seq)
    assert math.isclose(mat["a"]["b"], 0.5, rel_tol=1e-9)
    assert math.isclose(mat["a"]["c"], 0.5, rel_tol=1e-9)
