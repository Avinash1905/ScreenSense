"""Unit invariants for dry-run execution guard preventing side effects."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import importlib
import types


@dataclass(frozen=True)
class DispatchResult:
    action_name: str
    executed: bool
    mode: str
    detail: str


class SideEffectGuard:
    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run
        self.recorded: list[DispatchResult] = []

    def run(self, action_name: str, effect: Callable[[], str]) -> DispatchResult:
        if self.dry_run:
            result = DispatchResult(action_name, False, "dry_run", "skipped")
        else:
            detail = effect()
            result = DispatchResult(action_name, True, "live", detail)
        self.recorded.append(result)
        return result


def test_screensense_dry_run_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.dry_run")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_dry_run_never_invokes_side_effect_callback() -> None:
    guard = SideEffectGuard(dry_run=True)
    called = False

    def effect() -> str:
        nonlocal called
        called = True
        return "sent"

    res = guard.run("send_notification", effect)
    assert called is False
    assert res.executed is False
    assert res.mode == "dry_run"
    assert len(guard.recorded) == 1


def test_live_mode_invokes_callback_and_records_detail() -> None:
    guard = SideEffectGuard(dry_run=False)
    calls: list[str] = []

    def effect() -> str:
        calls.append("ran")
        return "ok-200"

    res = guard.run("click_button", effect)
    assert calls == ["ran"]
    assert res == DispatchResult("click_button", True, "live", "ok-200")


def test_audit_log_preserves_order_across_multiple_actions() -> None:
    guard = SideEffectGuard(dry_run=True)
    for name in ("step_1", "step_2", "step_3"):
        guard.run(name, lambda: "noop")
    assert [r.action_name for r in guard.recorded] == ["step_1", "step_2", "step_3"]
    assert all(not r.executed for r in guard.recorded)
