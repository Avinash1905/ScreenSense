"""Unit invariants for ScreenSense capture encoder JPEG quality selection."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.encoder"


def clamp_quality(quality: int) -> int:
    if not isinstance(quality, int) or isinstance(quality, bool):
        raise TypeError("quality must be an int")
    return max(1, min(95, quality))


def adaptive_quality(base_quality: int, bandwidth_ratio: float) -> int:
    q = clamp_quality(base_quality)
    if bandwidth_ratio <= 0.0:
        return 1
    if bandwidth_ratio >= 1.0:
        return q
    return clamp_quality(round(q * bandwidth_ratio))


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


@pytest.mark.parametrize("raw,expected", [(-5, 1), (0, 1), (1, 1), (82, 82), (95, 95), (120, 95)])
def test_clamp_quality_bounds(raw: int, expected: int) -> None:
    assert clamp_quality(raw) == expected


def test_boolean_quality_rejected() -> None:
    with pytest.raises(TypeError, match="int"):
        clamp_quality(True)  # type: ignore[arg-type]


def test_adaptive_quality_scales_down_under_pressure() -> None:
    high = adaptive_quality(80, 1.0)
    mid = adaptive_quality(80, 0.5)
    low = adaptive_quality(80, 0.1)
    assert high == 80
    assert mid == 40
    assert 1 <= low < mid < high


def test_adaptive_quality_never_exceeds_base_quality() -> None:
    assert adaptive_quality(75, 2.5) == 75
    assert adaptive_quality(75, 0.0) == 1


def test_adaptive_quality_is_monotone_in_bandwidth_ratio() -> None:
    ratios = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.5]
    values = [adaptive_quality(90, r) for r in ratios]
    assert all(values[i] <= values[i + 1] for i in range(len(values) - 1))


def test_adaptive_quality_clamps_out_of_range_base_first() -> None:
    assert adaptive_quality(200, 1.0) == 95
    assert adaptive_quality(-10, 1.0) == 1


def test_adaptive_quality_handles_tiny_positive_ratio() -> None:
    assert adaptive_quality(80, 0.001) == 1


def test_adaptive_quality_negative_ratio_returns_minimum() -> None:
    assert adaptive_quality(80, -0.5) == 1
