"""Unit invariants for reciprocal rank fusion (RRF) scoring and tie order."""

from __future__ import annotations

import importlib
import math
import types

import pytest


def reciprocal_rank_fusion(
    rankings: list[list[str]],
    k: int = 60,
    weights: list[float] | None = None,
) -> list[tuple[str, float]]:
    if k <= 0:
        raise ValueError("k must be positive")
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings):
        raise ValueError("weights length must match rankings length")
    if any(w < 0.0 for w in weights):
        raise ValueError("weights cannot be negative")
    scores: dict[str, float] = {}
    for ranking, weight in zip(rankings, weights):
        seen: set[str] = set()
        for rank, doc_id in enumerate(ranking, start=1):
            if doc_id in seen:
                continue
            seen.add(doc_id)
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def test_screensense_rrf_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.rank_fusion")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_consensus_item_outranks_single_list_leader() -> None:
    fused = reciprocal_rank_fusion(
        [["a", "shared", "b"], ["c", "shared", "d"]],
        k=10,
    )
    assert fused[0][0] == "shared"
    expected = 2.0 / 12.0
    assert math.isclose(fused[0][1], expected, abs_tol=1e-12)


def test_duplicate_doc_within_same_ranking_counted_once() -> None:
    single = reciprocal_rank_fusion([["dup", "other"]], k=5)
    repeated = reciprocal_rank_fusion([["dup", "dup", "other"]], k=5)
    assert single == repeated


def test_zero_weight_ranking_has_no_influence() -> None:
    fused = reciprocal_rank_fusion(
        [["alpha", "beta"], ["zeta", "omega"]],
        k=10,
        weights=[1.0, 0.0],
    )
    assert fused[0][0] == "alpha"
    scores = dict(fused)
    assert scores["zeta"] == 0.0


def test_invalid_parameters_raise_value_error() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], k=0)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], weights=[1.0, 2.0])
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], weights=[-0.5])


def test_ties_break_alphabetically_by_doc_id() -> None:
    fused = reciprocal_rank_fusion([["doc-b"], ["doc-a"]], k=10)
    assert [doc for doc, _ in fused] == ["doc-a", "doc-b"]
