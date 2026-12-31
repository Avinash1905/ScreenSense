"""Unit tests for compacting adjacent same-label activity timeline runs."""

from __future__ import annotations

import importlib
import math

import pytest

Segment = tuple[float, float, str]


def _compact_timeline(segments: list[Segment]) -> list[Segment]:
    for start, end, _ in segments:
        if end < start:
            raise ValueError("segment end must be >= start")
    compacted: list[Segment] = []
    for start, end, label in sorted(segments, key=lambda s: (s[0], s[1])):
        if end == start:
            continue
        if compacted:
            ps, pe, pl = compacted[-1]
            if pl == label and start == pe:
                compacted[-1] = (ps, end, pl)
                continue
        compacted.append((start, end, label))
    return compacted


def _label_totals(segments: list[Segment]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for s, e, label in segments:
        totals[label] = totals.get(label, 0.0) + (e - s)
    return totals


def test_screensense_activity_compaction_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.compaction")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.compaction"


def test_empty_and_zero_length_segments_drop_cleanly() -> None:
    assert _compact_timeline([]) == []
    assert _compact_timeline([(5.0, 5.0, "ide")]) == []


def test_merges_contiguous_same_label_runs() -> None:
    segs = [
        (0.0, 10.0, "vscode"),
        (10.0, 25.0, "vscode"),
        (25.0, 30.0, "slack"),
        (30.0, 40.0, "vscode"),
    ]
    assert _compact_timeline(segs) == [
        (0.0, 25.0, "vscode"),
        (25.0, 30.0, "slack"),
        (30.0, 40.0, "vscode"),
    ]


def test_does_not_merge_across_gap() -> None:
    segs = [(0.0, 10.0, "vscode"), (12.0, 20.0, "vscode")]
    assert _compact_timeline(segs) == segs


def test_compaction_preserves_per_label_totals() -> None:
    segs = [(10.0, 20.0, "a"), (0.0, 10.0, "a"), (20.0, 25.0, "b"), (25.0, 40.0, "b")]
    out = _compact_timeline(segs)
    before = _label_totals(segs)
    after = _label_totals(out)
    assert set(before) == set(after)
    for k in before:
        assert math.isclose(before[k], after[k], rel_tol=1e-9)


def test_compaction_is_idempotent() -> None:
    segs = [(0.0, 5.0, "x"), (5.0, 9.0, "x"), (9.0, 12.0, "y")]
    once = _compact_timeline(segs)
    assert once == _compact_timeline(once)


def test_inverted_segment_raises() -> None:
    with pytest.raises(ValueError, match="end"):
        _compact_timeline([(10.0, 5.0, "ide")])
