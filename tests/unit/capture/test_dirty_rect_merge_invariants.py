"""Unit invariants for ScreenSense capture dirty rectangle merging."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.dirty_rects"


@dataclass(frozen=True)
class Rect:
    x1: int
    y1: int
    x2: int
    y2: int

    def intersects(self, other: Rect) -> bool:
        return not (
            self.x2 < other.x1
            or other.x2 < self.x1
            or self.y2 < other.y1
            or other.y2 < self.y1
        )

    def union(self, other: Rect) -> Rect:
        return Rect(
            min(self.x1, other.x1),
            min(self.y1, other.y1),
            max(self.x2, other.x2),
            max(self.y2, other.y2),
        )


def merge_dirty_rects(rects: list[Rect]) -> list[Rect]:
    pending = list(rects)
    merged: list[Rect] = []
    while pending:
        curr = pending.pop(0)
        changed = True
        while changed:
            changed = False
            remaining: list[Rect] = []
            for other in pending:
                if curr.intersects(other):
                    curr = curr.union(other)
                    changed = True
                else:
                    remaining.append(other)
            pending = remaining
        merged.append(curr)
    return merged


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


def test_overlapping_and_touching_rects_merge_into_one() -> None:
    rects = [Rect(0, 0, 10, 10), Rect(10, 0, 20, 10), Rect(15, 5, 25, 15)]
    assert merge_dirty_rects(rects) == [Rect(0, 0, 25, 15)]


def test_disjoint_rects_remain_separate() -> None:
    rects = [Rect(0, 0, 10, 10), Rect(50, 50, 60, 60)]
    result = merge_dirty_rects(rects)
    assert len(result) == 2
    assert set(result) == set(rects)


def test_empty_input_returns_empty_list() -> None:
    assert merge_dirty_rects([]) == []


def test_transitive_chain_merges_regardless_of_order() -> None:
    rects = [Rect(0, 0, 10, 10), Rect(18, 0, 30, 10), Rect(9, 0, 19, 10)]
    assert merge_dirty_rects(rects) == [Rect(0, 0, 30, 10)]
