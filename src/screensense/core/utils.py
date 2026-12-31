"""Geometry, bounding-box, and validation utilities for ScreenSense."""

from __future__ import annotations

import time
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import TypeVar

from screensense.core.exceptions import ValidationError
from screensense.core.models import BoundingBox

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Point:
    """2D integer pixel coordinate."""

    x: int
    y: int


def utc_now_ms() -> int:
    """Return current Unix epoch timestamp in milliseconds."""
    return time.time_ns() // 1_000_000


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a numeric value into the inclusive interval [low, high]."""
    if low > high:
        raise ValidationError("clamp low bound cannot exceed high bound")
    return max(low, min(high, value))


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Divide numerator by denominator, returning default when denominator is zero."""
    return numerator / denominator if denominator != 0 else default


def ensure_positive_int(value: int, name: str) -> int:
    """Validate that value is a strictly positive integer."""
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValidationError(f"{name} must be a positive integer", context={name: value})
    return value


def ensure_unit_interval(value: float, name: str) -> float:
    """Validate that value lies within [0.0, 1.0]."""
    if not (0.0 <= value <= 1.0):
        raise ValidationError(f"{name} must be in [0.0, 1.0]", context={name: value})
    return value


def ensure_non_empty_str(value: str, name: str) -> str:
    """Validate and strip a non-empty string."""
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"{name} cannot be empty")
    return cleaned


def chunk_sequence(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    """Yield contiguous chunks of at most `size` elements."""
    ensure_positive_int(size, "size")
    for idx in range(0, len(items), size):
        yield items[idx : idx + size]


def normalize_bbox(x1: int, y1: int, x2: int, y2: int) -> BoundingBox:
    """Construct a BoundingBox from arbitrary corner coordinates."""
    left, right = (x1, x2) if x1 <= x2 else (x2, x1)
    top, bottom = (y1, y2) if y1 <= y2 else (y2, y1)
    return BoundingBox(x=left, y=top, width=right - left, height=bottom - top)


def clip_bbox(box: BoundingBox, container: BoundingBox) -> BoundingBox | None:
    """Clip a bounding box to a container box, returning None if disjoint."""
    return bbox_intersection(box, container)


def expand_bbox(box: BoundingBox, pad_x: int, pad_y: int | None = None) -> BoundingBox:
    """Expand or contract a bounding box symmetrically around its center."""
    py = pad_x if pad_y is None else pad_y
    width = max(0, box.width + 2 * pad_x)
    height = max(0, box.height + 2 * py)
    return BoundingBox(x=box.x - pad_x, y=box.y - py, width=width, height=height)


def bbox_intersection(a: BoundingBox, b: BoundingBox) -> BoundingBox | None:
    """Return the overlapping region of two boxes, or None if they do not overlap."""
    left = max(a.x, b.x)
    top = max(a.y, b.y)
    right = min(a.right, b.right)
    bottom = min(a.bottom, b.bottom)
    if right <= left or bottom <= top:
        return None
    return BoundingBox(x=left, y=top, width=right - left, height=bottom - top)


def bbox_union(a: BoundingBox, b: BoundingBox) -> BoundingBox:
    """Return the smallest bounding box containing both inputs."""
    left = min(a.x, b.x)
    top = min(a.y, b.y)
    right = max(a.right, b.right)
    bottom = max(a.bottom, b.bottom)
    return BoundingBox(x=left, y=top, width=right - left, height=bottom - top)


def bbox_intersects(a: BoundingBox, b: BoundingBox, *, gap: int = 0) -> bool:
    """Return True if two boxes overlap or lie within `gap` pixels of each other."""
    return (
        a.x <= b.right + gap
        and b.x <= a.right + gap
        and a.y <= b.bottom + gap
        and b.y <= a.bottom + gap
    )


def bbox_iou(a: BoundingBox, b: BoundingBox) -> float:
    """Compute Intersection-over-Union (IoU) between two bounding boxes."""
    inter = bbox_intersection(a, b)
    if inter is None:
        return 0.0
    union_area = a.area + b.area - inter.area
    return safe_divide(inter.area, union_area, default=0.0)


def bbox_center(box: BoundingBox) -> Point:
    """Return the integer center point of a bounding box."""
    return Point(x=box.x + box.width // 2, y=box.y + box.height // 2)


def merge_overlapping_bboxes(
    boxes: Iterable[BoundingBox],
    *,
    gap: int = 0,
) -> list[BoundingBox]:
    """Iteratively merge overlapping or near-adjacent boxes into minimal hulls."""
    pending = list(boxes)
    if not pending:
        return []
    merged = True
    while merged:
        merged = False
        result: list[BoundingBox] = []
        while pending:
            current = pending.pop(0)
            i = 0
            while i < len(pending):
                if bbox_intersects(current, pending[i], gap=gap):
                    current = bbox_union(current, pending.pop(i))
                    merged = True
                else:
                    i += 1
            result.append(current)
        pending = result
    pending.sort(key=lambda b: (b.y, b.x))
    return pending


def scale_bbox(box: BoundingBox, sx: float, sy: float | None = None) -> BoundingBox:
    """Scale a bounding box by horizontal/vertical factors using rounding."""
    factor_y = sx if sy is None else sy
    if sx < 0.0 or factor_y < 0.0:
        raise ValidationError("Scale factors must be non-negative")
    return BoundingBox(
        x=round(box.x * sx),
        y=round(box.y * factor_y),
        width=round(box.width * sx),
        height=round(box.height * factor_y),
    )
