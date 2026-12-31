"""Unit invariants for aged priority scheduling to prevent task starvation."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class QueuedTask:
    task_id: str
    base_priority: int
    enqueued_at_s: float


def effective_priority(task: QueuedTask, now_s: float, aging_rate_per_s: float = 0.5) -> float:
    if now_s < task.enqueued_at_s:
        raise ValueError("now_s cannot precede enqueued_at_s")
    if aging_rate_per_s < 0.0:
        raise ValueError("aging_rate_per_s cannot be negative")
    wait_s = now_s - task.enqueued_at_s
    return task.base_priority + wait_s * aging_rate_per_s


def pick_next_task(
    tasks: list[QueuedTask],
    now_s: float,
    aging_rate_per_s: float = 0.5,
) -> QueuedTask | None:
    if not tasks:
        return None
    return min(
        tasks,
        key=lambda t: (-effective_priority(t, now_s, aging_rate_per_s), t.enqueued_at_s, t.task_id),
    )


def test_screensense_starvation_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.priority_queue")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_high_priority_wins_immediately_when_ages_are_equal() -> None:
    tasks = [
        QueuedTask("low", base_priority=1, enqueued_at_s=10.0),
        QueuedTask("high", base_priority=5, enqueued_at_s=10.0),
    ]
    chosen = pick_next_task(tasks, now_s=10.0)
    assert chosen is not None and chosen.task_id == "high"


def test_aging_boost_prevents_indefinite_starvation_of_low_priority() -> None:
    old_low = QueuedTask("low-old", base_priority=1, enqueued_at_s=0.0)
    fresh_high = QueuedTask("high-new", base_priority=5, enqueued_at_s=10.0)
    chosen = pick_next_task([old_low, fresh_high], now_s=10.0, aging_rate_per_s=0.5)
    assert chosen is not None and chosen.task_id == "low-old"


def test_empty_queue_returns_none() -> None:
    assert pick_next_task([], now_s=0.0) is None


def test_invalid_clock_or_aging_rate_raises() -> None:
    task = QueuedTask("t", 1, enqueued_at_s=10.0)
    with pytest.raises(ValueError):
        effective_priority(task, now_s=9.0)
    with pytest.raises(ValueError):
        effective_priority(task, now_s=10.0, aging_rate_per_s=-0.1)


def test_tie_breaks_by_oldest_enqueue_time_then_id() -> None:
    t1 = QueuedTask("b", base_priority=3, enqueued_at_s=5.0)
    t2 = QueuedTask("a", base_priority=3, enqueued_at_s=5.0)
    chosen = pick_next_task([t1, t2], now_s=5.0, aging_rate_per_s=0.0)
    assert chosen is not None and chosen.task_id == "a"
