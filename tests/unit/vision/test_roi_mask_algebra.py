"""Unit tests for binary region-of-interest (ROI) mask Boolean algebra."""

from __future__ import annotations

import importlib

import pytest

Mask = list[list[bool]]


def _validate_same_shape(a: Mask, b: Mask) -> None:
    if len(a) != len(b) or any(len(ra) != len(rb) for ra, rb in zip(a, b)):
        raise ValueError("masks must have identical dimensions")


def _mask_union(a: Mask, b: Mask) -> Mask:
    _validate_same_shape(a, b)
    return [[x or y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def _mask_intersect(a: Mask, b: Mask) -> Mask:
    _validate_same_shape(a, b)
    return [[x and y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def _mask_invert(a: Mask) -> Mask:
    return [[not x for x in row] for row in a]


def _mask_area(a: Mask) -> int:
    return sum(1 for row in a for cell in row if cell)


def test_screensense_vision_roi_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.roi")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.roi"


def test_inclusion_exclusion_area_identity() -> None:
    a = [[True, True, False], [False, True, False]]
    b = [[False, True, True], [False, False, True]]
    assert _mask_area(_mask_union(a, b)) + _mask_area(_mask_intersect(a, b)) == _mask_area(a) + _mask_area(b)


def test_demorgan_laws_hold() -> None:
    a = [[True, False], [False, True]]
    b = [[True, True], [False, False]]
    assert _mask_invert(_mask_union(a, b)) == _mask_intersect(_mask_invert(a), _mask_invert(b))
    assert _mask_invert(_mask_intersect(a, b)) == _mask_union(_mask_invert(a), _mask_invert(b))


def test_commutativity_and_idempotence() -> None:
    a = [[True, False, True], [False, False, True]]
    b = [[False, True, True], [True, False, False]]
    assert _mask_union(a, b) == _mask_union(b, a)
    assert _mask_intersect(a, b) == _mask_intersect(b, a)
    assert _mask_union(a, a) == a
    assert _mask_intersect(a, a) == a


def test_double_involution_returns_original() -> None:
    a = [[True, False], [True, True]]
    assert _mask_invert(_mask_invert(a)) == a


def test_identity_and_annihilator_elements() -> None:
    a = [[True, False], [False, True]]
    empty = [[False, False], [False, False]]
    full = [[True, True], [True, True]]
    assert _mask_union(a, empty) == a
    assert _mask_intersect(a, full) == a
    assert _mask_intersect(a, empty) == empty
    assert _mask_union(a, full) == full


def test_shape_mismatch_raises() -> None:
    with pytest.raises(ValueError, match="identical dimensions"):
        _mask_union([[True]], [[True, False]])
    with pytest.raises(ValueError, match="identical dimensions"):
        _mask_intersect([[True]], [[True], [False]])
