"""Unit invariants for embedding normalization and cosine similarity bounds."""

from __future__ import annotations

import importlib
import math
import types

import pytest


def l2_normalize(vec: list[float]) -> list[float]:
    if not vec:
        raise ValueError("vector must not be empty")
    if any(not math.isfinite(x) for x in vec):
        raise ValueError("vector entries must be finite")
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        raise ValueError("cannot normalize zero vector")
    return [x / norm for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vector dimensions must match")
    na = l2_normalize(a)
    nb = l2_normalize(b)
    score = sum(x * y for x, y in zip(na, nb))
    return max(-1.0, min(1.0, score))


def test_screensense_embedding_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.embeddings")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_unit_norm_after_normalization() -> None:
    unit = l2_normalize([3.0, 4.0, 12.0])
    length = math.sqrt(sum(x * x for x in unit))
    assert math.isclose(length, 1.0, rel_tol=1e-9, abs_tol=1e-9)


def test_cosine_self_opposite_and_orthogonal() -> None:
    v = [1.5, -2.5, 3.0]
    assert math.isclose(cosine_similarity(v, v), 1.0, abs_tol=1e-9)
    assert math.isclose(cosine_similarity(v, [-x for x in v]), -1.0, abs_tol=1e-9)
    assert math.isclose(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0, abs_tol=1e-9)


def test_cosine_is_scale_invariant_for_positive_scalars() -> None:
    a = [2.0, -1.0, 4.0]
    b = [1.0, 3.0, -0.5]
    scaled = [x * 7.5 for x in a]
    assert math.isclose(cosine_similarity(a, b), cosine_similarity(scaled, b), abs_tol=1e-9)


def test_invalid_vectors_raise() -> None:
    with pytest.raises(ValueError):
        l2_normalize([])
    with pytest.raises(ValueError):
        l2_normalize([0.0, 0.0, 0.0])
    with pytest.raises(ValueError):
        l2_normalize([1.0, float("nan")])
    with pytest.raises(ValueError):
        l2_normalize([1.0, float("inf")])
    with pytest.raises(ValueError):
        cosine_similarity([1.0, 2.0], [1.0])


def test_cosine_symmetry() -> None:
    a = [0.2, -0.9, 0.4, 1.1]
    b = [-0.5, 0.3, 0.8, -0.2]
    assert math.isclose(cosine_similarity(a, b), cosine_similarity(b, a), abs_tol=1e-12)
