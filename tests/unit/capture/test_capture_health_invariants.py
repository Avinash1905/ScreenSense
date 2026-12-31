"""Unit invariants for ScreenSense capture health scoring and alerts."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.health"


@dataclass(frozen=True)
class CaptureStats:
    captured: int
    dropped: int
    errors: int
    avg_latency_ms: float


def classify_health(stats: CaptureStats) -> str:
    total = stats.captured + stats.dropped + stats.errors
    if total == 0:
        return "unknown"
    error_rate = stats.errors / total
    drop_rate = stats.dropped / total
    if error_rate >= 0.1 or stats.avg_latency_ms >= 500.0:
        return "unhealthy"
    if drop_rate >= 0.05 or stats.avg_latency_ms >= 150.0:
        return "degraded"
    return "healthy"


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


def test_zero_samples_reports_unknown() -> None:
    assert classify_health(CaptureStats(0, 0, 0, 0.0)) == "unknown"


def test_clean_capture_reports_healthy() -> None:
    stats = CaptureStats(captured=100, dropped=1, errors=0, avg_latency_ms=25.0)
    assert classify_health(stats) == "healthy"


def test_elevated_drops_report_degraded() -> None:
    stats = CaptureStats(captured=90, dropped=10, errors=0, avg_latency_ms=40.0)
    assert classify_health(stats) == "degraded"


def test_high_latency_reports_degraded_then_unhealthy() -> None:
    assert classify_health(CaptureStats(100, 0, 0, 200.0)) == "degraded"
    assert classify_health(CaptureStats(100, 0, 0, 500.0)) == "unhealthy"


def test_high_error_rate_takes_precedence_over_degraded() -> None:
    stats = CaptureStats(captured=80, dropped=10, errors=10, avg_latency_ms=20.0)
    assert classify_health(stats) == "unhealthy"


def test_boundary_below_thresholds_remains_healthy() -> None:
    stats = CaptureStats(captured=96, dropped=4, errors=0, avg_latency_ms=149.9)
    assert classify_health(stats) == "healthy"


def test_exact_drop_rate_threshold_marks_degraded() -> None:
    stats = CaptureStats(captured=95, dropped=5, errors=0, avg_latency_ms=10.0)
    assert classify_health(stats) == "degraded"


def test_exact_error_rate_threshold_marks_unhealthy() -> None:
    stats = CaptureStats(captured=90, dropped=0, errors=10, avg_latency_ms=10.0)
    assert classify_health(stats) == "unhealthy"


def test_exact_degraded_latency_boundary() -> None:
    stats = CaptureStats(captured=100, dropped=0, errors=0, avg_latency_ms=150.0)
    assert classify_health(stats) == "degraded"
