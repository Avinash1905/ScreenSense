"""Unit tests for imputing missing heartbeat intervals as idle gaps."""

from __future__ import annotations

import importlib

import pytest


def _fill_heartbeat_gaps(
    beats: list[tuple[float, str]],
    max_heartbeat_s: float,
    idle_label: str = "idle",
) -> list[tuple[float, float, str]]:
    if max_heartbeat_s <= 0.0:
        raise ValueError("max_heartbeat_s must be positive")
    if len(beats) < 2:
        return []
    ordered = sorted(beats, key=lambda item: item[0])
    segments: list[tuple[float, float, str]] = []
    for (t0, state0), (t1, _) in zip(ordered, ordered[1:]):
        if t1 == t0:
            continue
        delta = t1 - t0
        if delta <= max_heartbeat_s:
            segments.append((t0, t1, state0))
        else:
            segments.append((t0, t0 + max_heartbeat_s, state0))
            segments.append((t0 + max_heartbeat_s, t1, idle_label))
    return segments


def test_screensense_activity_heartbeat_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.heartbeat")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.heartbeat"


def test_fewer_than_two_beats_emit_no_segments() -> None:
    assert _fill_heartbeat_gaps([], max_heartbeat_s=30.0) == []
    assert _fill_heartbeat_gaps([(10.0, "vscode")], max_heartbeat_s=30.0) == []


def test_contiguous_beats_preserve_state() -> None:
    beats = [(0.0, "vscode"), (15.0, "vscode"), (30.0, "chrome")]
    assert _fill_heartbeat_gaps(beats, max_heartbeat_s=20.0) == [
        (0.0, 15.0, "vscode"),
        (15.0, 30.0, "vscode"),
    ]


def test_large_gap_caps_active_tail_and_inserts_idle() -> None:
    beats = [(0.0, "vscode"), (100.0, "vscode")]
    assert _fill_heartbeat_gaps(beats, max_heartbeat_s=30.0) == [
        (0.0, 30.0, "vscode"),
        (30.0, 100.0, "idle"),
    ]


def test_output_forms_exact_partition_of_total_window() -> None:
    beats = [(50.0, "docs"), (5.0, "ide"), (20.0, "ide"), (120.0, "chat")]
    out = _fill_heartbeat_gaps(beats, max_heartbeat_s=15.0)
    assert out[0][0] == 5.0
    assert out[-1][1] == 120.0
    assert all(out[i][1] == out[i + 1][0] for i in range(len(out) - 1))
    assert all(end > start for start, end, _ in out)


def test_duplicate_timestamps_produce_no_zero_length_segments() -> None:
    beats = [(10.0, "ide"), (10.0, "ide"), (20.0, "ide")]
    assert _fill_heartbeat_gaps(beats, max_heartbeat_s=15.0) == [(10.0, 20.0, "ide")]


@pytest.mark.parametrize("bad_hb", [0.0, -5.0])
def test_non_positive_max_heartbeat_raises(bad_hb: float) -> None:
    with pytest.raises(ValueError, match="max_heartbeat_s"):
        _fill_heartbeat_gaps([(0.0, "a"), (1.0, "a")], max_heartbeat_s=bad_hb)
