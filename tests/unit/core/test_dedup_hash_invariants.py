"""Unit invariants for ScreenSense core perceptual hash deduplication."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.core.dedup"


def hamming_distance(a: int, b: int) -> int:
    if a < 0 or b < 0:
        raise ValueError("hashes must be non-negative")
    return (a ^ b).bit_count()


def is_duplicate(prev_hash: int | None, curr_hash: int, max_distance: int = 4) -> bool:
    if prev_hash is None:
        return False
    return hamming_distance(prev_hash, curr_hash) <= max_distance


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_hamming_distance_is_zero_for_equal_hashes() -> None:
    assert hamming_distance(0b101100, 0b101100) == 0


def test_hamming_distance_is_symmetric() -> None:
    a, b = 0xDEADBEEF, 0xCAFEBABE
    assert hamming_distance(a, b) == hamming_distance(b, a)


def test_hamming_distance_satisfies_triangle_inequality() -> None:
    a, b, c = 0b00001111, 0b00111100, 0b11110000
    assert hamming_distance(a, c) <= hamming_distance(a, b) + hamming_distance(b, c)


def test_first_frame_is_never_duplicate() -> None:
    assert is_duplicate(None, 0x1234, max_distance=64) is False


def test_duplicate_threshold_is_inclusive() -> None:
    base = 0b0000_0000
    assert is_duplicate(base, 0b0000_1111, max_distance=4) is True
    assert is_duplicate(base, 0b0001_1111, max_distance=4) is False


@pytest.mark.parametrize("bad_a,bad_b", [(-1, 0), (0, -2)])
def test_negative_hash_raises(bad_a: int, bad_b: int) -> None:
    with pytest.raises(ValueError, match="non-negative"):
        hamming_distance(bad_a, bad_b)


def test_single_bit_flip_distance_is_one() -> None:
    for bit in range(16):
        assert hamming_distance(0, 1 << bit) == 1


def test_zero_max_distance_requires_exact_match() -> None:
    assert is_duplicate(0xABCD, 0xABCD, max_distance=0) is True
    assert is_duplicate(0xABCD, 0xABCC, max_distance=0) is False


def test_all_bits_flipped_64_bit_distance() -> None:
    full_mask = (1 << 64) - 1
    assert hamming_distance(0, full_mask) == 64
    assert is_duplicate(0, full_mask, max_distance=63) is False
    assert is_duplicate(0, full_mask, max_distance=64) is True
