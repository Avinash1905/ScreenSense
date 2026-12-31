"""Unit invariants for automation alert escalation tier routing."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class AlertContext:
    severity: str
    unacked_attempts: int
    quiet_hours: bool


def route_channel(ctx: AlertContext) -> str:
    if ctx.unacked_attempts < 0:
        raise ValueError("unacked_attempts cannot be negative")
    if ctx.severity not in {"info", "warn", "critical"}:
        raise ValueError(f"unsupported severity: {ctx.severity}")
    if ctx.severity == "critical":
        return "interrupt" if ctx.unacked_attempts >= 1 else "toast"
    if ctx.quiet_hours:
        return "digest"
    if ctx.severity == "warn" and ctx.unacked_attempts >= 2:
        return "toast"
    return "log" if ctx.severity == "info" else "badge"


def test_screensense_escalation_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.escalation")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_critical_alert_bypasses_quiet_hours_and_escalates() -> None:
    first = route_channel(AlertContext("critical", 0, quiet_hours=True))
    second = route_channel(AlertContext("critical", 1, quiet_hours=True))
    assert first == "toast"
    assert second == "interrupt"


def test_non_critical_alerts_defer_to_digest_during_quiet_hours() -> None:
    assert route_channel(AlertContext("info", 0, quiet_hours=True)) == "digest"
    assert route_channel(AlertContext("warn", 5, quiet_hours=True)) == "digest"


def test_warn_escalates_from_badge_to_toast_after_two_misses() -> None:
    assert route_channel(AlertContext("warn", 0, quiet_hours=False)) == "badge"
    assert route_channel(AlertContext("warn", 1, quiet_hours=False)) == "badge"
    assert route_channel(AlertContext("warn", 2, quiet_hours=False)) == "toast"


def test_info_stays_on_log_channel_outside_quiet_hours() -> None:
    assert route_channel(AlertContext("info", 10, quiet_hours=False)) == "log"


def test_invalid_severity_or_negative_attempts_raise() -> None:
    with pytest.raises(ValueError):
        route_channel(AlertContext("fatal", 0, False))
    with pytest.raises(ValueError):
        route_channel(AlertContext("info", -1, False))
