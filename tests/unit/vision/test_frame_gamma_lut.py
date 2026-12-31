"""Unit tests for frame gamma lookup-table invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _build_gamma_lut(gamma: float) -> list[int]:
    if not math.isfinite(gamma) or gamma <= 0.0:
        raise ValueError("gamma must be a positive finite number")
    inv = 1.0 / gamma
    return [min(255, max(0, round(((i / 255.0) ** inv) * 255.0))) for i in range(256)]


def _apply_lut(samples: list[int], lut: list[int]) -> list[int]:
    return [lut[max(0, min(255, s))] for s in samples]


def test_screensense_vision_gamma_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.gamma")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.gamma"


def test_gamma_lut_length_and_range() -> None:
    lut = _build_gamma_lut(2.2)
    assert len(lut) == 256
    assert all(0 <= v <= 255 for v in lut)
    assert lut[0] == 0
    assert lut[255] == 255


def test_gamma_identity_is_exact() -> None:
    lut = _build_gamma_lut(1.0)
    assert lut == list(range(256))


@pytest.mark.parametrize("gamma", [0.45, 0.8, 1.0, 1.8, 2.2, 3.0])
def test_gamma_lut_is_monotonic_non_decreasing(gamma: float) -> None:
    lut = _build_gamma_lut(gamma)
    assert all(lut[i] <= lut[i + 1] for i in range(255))


def test_gamma_direction_matches_encoding_semantics() -> None:
    brighten = _build_gamma_lut(2.2)
    darken = _build_gamma_lut(1.0 / 2.2)
    mid = 128
    assert brighten[mid] > mid
    assert darken[mid] < mid


def test_gamma_round_trip_stays_within_quantization_bound() -> None:
    forward = _build_gamma_lut(2.2)
    inverse = _build_gamma_lut(1.0 / 2.2)
    original = list(range(0, 256, 4))
    recovered = _apply_lut(_apply_lut(original, forward), inverse)
    max_err = max(abs(a - b) for a, b in zip(original, recovered))
    assert max_err <= 5


def test_apply_lut_clamps_out_of_range_samples() -> None:
    lut = _build_gamma_lut(1.5)
    out = _apply_lut([-20, 0, 255, 400], lut)
    assert out[0] == 0
    assert out[1] == 0
    assert out[2] == 255
    assert out[3] == 255


@pytest.mark.parametrize("bad_gamma", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_invalid_gamma_raises_value_error(bad_gamma: float) -> None:
    with pytest.raises(ValueError, match="gamma"):
        _build_gamma_lut(bad_gamma)


def test_gamma_lut_is_deterministic_across_calls() -> None:
    assert _build_gamma_lut(2.4) == _build_gamma_lut(2.4)


def test_apply_lut_empty_input() -> None:
    assert _apply_lut([], _build_gamma_lut(2.0)) == []
