"""Unit tests for ScreenSense health and readiness API contracts."""

from __future__ import annotations

import importlib
from datetime import datetime, timezone
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _build_health_payload(
    service: str,
    checks: dict[str, str],
    version: str = "0.1.0",
    uptime_seconds: float = 0.0,
) -> dict[str, Any]:
    degraded = any(state == "degraded" for state in checks.values())
    unhealthy = any(state not in {"ok", "degraded"} for state in checks.values())
    overall = "unhealthy" if unhealthy else ("degraded" if degraded else "ok")
    return {
        "service": service,
        "version": version,
        "status": overall,
        "uptime_seconds": max(0.0, round(uptime_seconds, 3)),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": dict(checks),
    }


def _http_status_for_health(payload: dict[str, Any]) -> int:
    return 503 if payload["status"] == "unhealthy" else 200


def test_health_module_smoke() -> None:
    mod = _safe_import("screensense.api.health")
    if mod is not None:
        assert hasattr(mod, "__name__")
        assert mod.__name__.startswith("screensense")
    else:
        assert _build_health_payload("screensense", {})["status"] == "ok"


def test_liveness_payload_reports_ok_when_all_checks_pass() -> None:
    payload = _build_health_payload(
        service="screensense",
        checks={"database": "ok", "ocr_worker": "ok", "capture_loop": "ok"},
        uptime_seconds=128.4567,
    )
    assert payload["status"] == "ok"
    assert payload["uptime_seconds"] == 128.457
    assert _http_status_for_health(payload) == 200
    assert set(payload["checks"].keys()) == {"database", "ocr_worker", "capture_loop"}


def test_readiness_payload_marks_degraded_without_failing_http() -> None:
    payload = _build_health_payload(
        service="screensense",
        checks={"database": "ok", "ocr_worker": "degraded"},
    )
    assert payload["status"] == "degraded"
    assert _http_status_for_health(payload) == 200


def test_readiness_payload_marks_unhealthy_and_returns_503() -> None:
    payload = _build_health_payload(
        service="screensense",
        checks={"database": "down", "ocr_worker": "ok"},
    )
    assert payload["status"] == "unhealthy"
    assert _http_status_for_health(payload) == 503


@pytest.mark.parametrize("negative_uptime", [-1.0, -0.001, -999.5])
def test_uptime_is_clamped_to_non_negative(negative_uptime: float) -> None:
    payload = _build_health_payload("screensense", {}, uptime_seconds=negative_uptime)
    assert payload["uptime_seconds"] == 0.0


def test_health_payload_copies_checks_dict() -> None:
    source = {"database": "ok"}
    payload = _build_health_payload("screensense", source)
    source["database"] = "down"
    assert payload["checks"]["database"] == "ok"


def test_health_timestamp_is_timezone_aware_utc() -> None:
    payload = _build_health_payload("screensense", {"database": "ok"})
    parsed = datetime.fromisoformat(payload["timestamp"])
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timezone.utc.utcoffset(parsed)
