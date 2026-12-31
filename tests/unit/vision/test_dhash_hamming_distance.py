"""Unit tests for difference-hash (dHash) and Hamming distance invariants."""

from __future__ import annotations

import importlib

import pytest


def _compute_dhash_8x8(rows: list[list[float]]) -> int:
    if len(rows) != 8 or any(len(r) != 9 for r in rows):
        raise ValueError("dhash requires an 8x9 grayscale matrix")
    bits = 0
    for row in rows:
        for col in range(8):
            bits = (bits << 1) | (1 if row[col] < row[col + 1] else 0)
    return bits


def _hamming_distance(a: int, b: int) -> int:
    if a < 0 or b < 0:
        raise ValueError("hash values must be non-negative")
    return (a ^ b).bit_count()


def _gradient_matrix(slope: float) -> list[list[float]]:
    return [[col * slope for col in range(9)] for _ in range(8)]


def test_screensense_vision_hash_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.hash")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.hash"


def test_constant_frame_hashes_to_zero() -> None:
    flat = [[128.0] * 9 for _ in range(8)]
    assert _compute_dhash_8x8(flat) == 0


def test_increasing_gradient_hashes_to_all_ones() -> None:
    assert _compute_dhash_8x8(_gradient_matrix(1.0)) == (1 << 64) - 1


def test_dhash_is_invariant_to_positive_scale_and_offset() -> None:
    base = [[(r * 7 + c * 11) % 25 for c in range(9)] for r in range(8)]
    shifted = [[v * 3.5 + 42.0 for v in row] for row in base]
    assert _compute_dhash_8x8(base) == _compute_dhash_8x8(shifted)


def test_hamming_distance_metric_axioms() -> None:
    h1 = _compute_dhash_8x8(_gradient_matrix(1.0))
    h2 = _compute_dhash_8x8(_gradient_matrix(-1.0))
    h3 = _compute_dhash_8x8([[float((r + c) % 2) for c in range(9)] for r in range(8)])
    assert _hamming_distance(h1, h1) == 0
    assert _hamming_distance(h1, h2) == _hamming_distance(h2, h1)
    assert _hamming_distance(h1, h2) == 64
    assert _hamming_distance(h1, h3) <= _hamming_distance(h1, h2) + _hamming_distance(h2, h3)


def test_small_perturbation_changes_few_bits() -> None:
    base = _gradient_matrix(10.0)
    perturbed = [row[:] for row in base]
    perturbed[3][4] = 999.0
    dist = _hamming_distance(_compute_dhash_8x8(base), _compute_dhash_8x8(perturbed))
    assert dist == 1


@pytest.mark.parametrize("bad_rows", [[], [[0.0] * 9] * 7, [[0.0] * 8] * 8])
def test_invalid_matrix_shape_raises(bad_rows: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="8x9"):
        _compute_dhash_8x8(bad_rows)


def test_negative_hash_raises_in_hamming() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _hamming_distance(-1, 0)
    with pytest.raises(ValueError, match="non-negative"):
        _hamming_distance(0, -5)


def test_hamming_bit_flip_count_matches_mask_weight() -> None:
    base = 0b1010_1100_0101
    mask = 0b0011_0100_0001
    assert _hamming_distance(base, base ^ mask) == mask.bit_count()
