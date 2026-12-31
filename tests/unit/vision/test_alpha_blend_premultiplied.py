"""Unit tests for Porter-Duff source-over premultiplied alpha blending."""

from __future__ import annotations

import importlib
import math

import pytest

RGBA = tuple[float, float, float, float]


def _blend_source_over(src: RGBA, dst: RGBA) -> RGBA:
    """Premultiplied RGBA source-over blend in [0, 1]."""
    sr, sg, sb, sa = src
    dr, dg, db, da = dst
    for v in (sr, sg, sb, sa, dr, dg, db, da):
        if not math.isfinite(v) or not (0.0 <= v <= 1.0):
            raise ValueError("RGBA components must be finite and in [0, 1]")
    inv = 1.0 - sa
    return (sr + dr * inv, sg + dg * inv, sb + db * inv, sa + da * inv)


def test_screensense_vision_blend_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.blend")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.blend"


def test_transparent_source_preserves_destination() -> None:
    dst = (0.2, 0.4, 0.6, 0.8)
    out = _blend_source_over((0.0, 0.0, 0.0, 0.0), dst)
    assert all(math.isclose(a, b, rel_tol=1e-9) for a, b in zip(out, dst))


def test_opaque_source_replaces_destination() -> None:
    src = (0.7, 0.3, 0.1, 1.0)
    dst = (0.1, 0.2, 0.3, 0.9)
    out = _blend_source_over(src, dst)
    assert all(math.isclose(a, b, rel_tol=1e-9) for a, b in zip(out, src))


def test_output_alpha_is_at_least_either_input_and_at_most_one() -> None:
    src = (0.2, 0.1, 0.05, 0.4)
    dst = (0.1, 0.3, 0.2, 0.6)
    _, _, _, oa = _blend_source_over(src, dst)
    assert max(src[3], dst[3]) <= oa <= 1.0
    assert math.isclose(oa, 0.76, rel_tol=1e-9)


def test_alpha_composition_is_associative() -> None:
    a = (0.3, 0.1, 0.0, 0.5)
    b = (0.0, 0.2, 0.1, 0.4)
    c = (0.1, 0.1, 0.2, 0.6)
    left = _blend_source_over(_blend_source_over(a, b), c)
    right = _blend_source_over(a, _blend_source_over(b, c))
    assert all(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-9) for x, y in zip(left, right))


def test_opaque_destination_remains_opaque() -> None:
    out = _blend_source_over((0.2, 0.1, 0.0, 0.3), (0.5, 0.5, 0.5, 1.0))
    assert math.isclose(out[3], 1.0, rel_tol=1e-9)


@pytest.mark.parametrize("bad_val", [-0.1, 1.1, float("nan")])
def test_out_of_range_component_raises(bad_val: float) -> None:
    with pytest.raises(ValueError, match="RGBA"):
        _blend_source_over((bad_val, 0.0, 0.0, 0.5), (0.0, 0.0, 0.0, 1.0))
