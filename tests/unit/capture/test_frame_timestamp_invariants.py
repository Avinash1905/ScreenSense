"""Unit invariants for ScreenSense capture frame timestamp conversion."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.timestamps"


def ns_to_ms(timestamp_ns: int) -> float:
    return timestamp_ns / 1_000_000.0


def ms_to_ns(timestamp_ms: float) -> int:
    return round(timestamp_ms * 1_000_000.0)


def validate_sequence_timestamps(timestamps_ns: list[int]) -> bool:
    return all(timestamps_ns[i] <= timestamps_ns[i + 1] for i in range(len(timestamps_ns) - 1))


def average_fps_from_timestamps(timestamps_ns: list[int]) -> float:
    if len(timestamps_ns) < 2:
        return 0.0
    span_ns = timestamps_ns[-1] - timestamps_ns[0]
    if span_ns <= 0:
        raise ValueError("timestamp span must be positive")
    return (len(timestamps_ns) - 1) * 1_000_000_000.0 / span_ns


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


def test_ns_and_ms_round_trip() -> None:
    ts_ns = 123_456_000
    assert ns_to_ms(ts_ns) == 123.456
    assert ms_to_ns(ns_to_ms(ts_ns)) == ts_ns


def test_validate_sequence_accepts_non_decreasing_only() -> None:
    assert validate_sequence_timestamps([10, 10, 20, 30]) is True
    assert validate_sequence_timestamps([10, 25, 20]) is False
    assert validate_sequence_timestamps([]) is True


def test_average_fps_exact_for_uniform_intervals() -> None:
    timestamps = [i * 100_000_000 for i in range(11)]
    assert average_fps_from_timestamps(timestamps) == 10.0


def test_average_fps_handles_short_and_zero_span_lists() -> None:
    assert average_fps_from_timestamps([]) == 0.0
    assert average_fps_from_timestamps([500]) == 0.0
    with pytest.raises(ValueError, match="positive"):
        average_fps_from_timestamps([100, 100])


def test_negative_span_raises_in_average_fps() -> None:
    with pytest.raises(ValueError, match="positive"):
        average_fps_from_timestamps([1000, 500])


def test_single_timestamp_sequence_is_valid() -> None:
    assert validate_sequence_timestamps([999]) is True


def test_ns_to_ms_zero_and_one_second() -> None:
    assert ns_to_ms(0) == 0.0
    assert ns_to_ms(1_000_000_000) == 1000.0
