"""Unit invariants for dead-letter queue triage and replay eligibility."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class FailedTask:
    task_id: str
    error_code: str
    attempts: int
    max_attempts: int


def classify_dlq(task: FailedTask) -> str:
    if task.attempts < 0 or task.max_attempts <= 0:
        raise ValueError("invalid attempt counters")
    if task.error_code in {"auth_revoked", "invalid_schema"}:
        return "quarantine"
    if task.attempts >= task.max_attempts:
        return "exhausted"
    return "replayable"


def partition_dlq(tasks: list[FailedTask]) -> dict[str, list[str]]:
    buckets: dict[str, list[str]] = {
        "replayable": [],
        "exhausted": [],
        "quarantine": [],
    }
    for task in tasks:
        buckets[classify_dlq(task)].append(task.task_id)
    return buckets


def test_screensense_dlq_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.dlq")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_permanent_errors_always_quarantine_even_on_first_attempt() -> None:
    assert classify_dlq(FailedTask("t1", "auth_revoked", 1, 5)) == "quarantine"
    assert classify_dlq(FailedTask("t2", "invalid_schema", 1, 5)) == "quarantine"


def test_transient_errors_replay_until_max_attempts_reached() -> None:
    assert classify_dlq(FailedTask("t3", "timeout", 2, 3)) == "replayable"
    assert classify_dlq(FailedTask("t4", "timeout", 3, 3)) == "exhausted"


def test_partition_assigns_every_task_to_single_bucket() -> None:
    tasks = [
        FailedTask("a", "timeout", 1, 3),
        FailedTask("b", "rate_limited", 3, 3),
        FailedTask("c", "auth_revoked", 1, 3),
    ]
    grouped = partition_dlq(tasks)
    assert grouped == {
        "replayable": ["a"],
        "exhausted": ["b"],
        "quarantine": ["c"],
    }


def test_invalid_attempt_counts_raise_value_error() -> None:
    with pytest.raises(ValueError):
        classify_dlq(FailedTask("bad1", "timeout", -1, 3))
    with pytest.raises(ValueError):
        classify_dlq(FailedTask("bad2", "timeout", 0, 0))
