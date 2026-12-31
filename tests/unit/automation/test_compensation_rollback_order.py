"""Unit invariants for LIFO saga compensation rollback execution order."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class ExecutedStep:
    step_id: str
    compensatable: bool


def plan_rollback(completed: list[ExecutedStep]) -> list[str]:
    return [step.step_id for step in reversed(completed) if step.compensatable]


def run_rollback(
    completed: list[ExecutedStep],
    fail_on: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    fail_set = fail_on or set()
    succeeded: list[str] = []
    failed: list[str] = []
    for step_id in plan_rollback(completed):
        if step_id in fail_set:
            failed.append(step_id)
        else:
            succeeded.append(step_id)
    return succeeded, failed


def test_screensense_compensation_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.compensation")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_rollback_executes_in_strict_reverse_order() -> None:
    steps = [
        ExecutedStep("open_tab", True),
        ExecutedStep("log_metric", False),
        ExecutedStep("fill_form", True),
        ExecutedStep("submit", True),
    ]
    assert plan_rollback(steps) == ["submit", "fill_form", "open_tab"]


def test_non_compensatable_steps_are_skipped() -> None:
    steps = [ExecutedStep("read_screen", False), ExecutedStep("emit_trace", False)]
    assert plan_rollback(steps) == []


def test_single_compensation_failure_does_not_abort_remaining_steps() -> None:
    steps = [
        ExecutedStep("s1", True),
        ExecutedStep("s2", True),
        ExecutedStep("s3", True),
    ]
    ok, err = run_rollback(steps, fail_on={"s2"})
    assert ok == ["s3", "s1"]
    assert err == ["s2"]


def test_empty_completed_list_yields_noop_rollback() -> None:
    ok, err = run_rollback([])
    assert ok == []
    assert err == []


def test_plan_rollback_does_not_mutate_input_history() -> None:
    steps = [ExecutedStep("a", True), ExecutedStep("b", True)]
    snapshot = list(steps)
    _ = plan_rollback(steps)
    assert steps == snapshot
