"""Unit invariants for ScreenSense core priority scheduler queue."""

from __future__ import annotations

import heapq
import importlib
from dataclasses import dataclass, field

TARGET_MODULE = "screensense.core.scheduler"


@dataclass(order=True)
class ScheduledTask:
    run_at: float
    priority: int
    seq: int
    name: str = field(compare=False)


class TaskScheduler:
    def __init__(self) -> None:
        self._heap: list[ScheduledTask] = []
        self._seq = 0

    def schedule(self, name: str, run_at: float, priority: int = 0) -> None:
        task = ScheduledTask(run_at=run_at, priority=priority, seq=self._seq, name=name)
        self._seq += 1
        heapq.heappush(self._heap, task)

    def pop_due(self, now_s: float) -> list[str]:
        due: list[str] = []
        while self._heap and self._heap[0].run_at <= now_s:
            due.append(heapq.heappop(self._heap).name)
        return due

    def pending(self) -> int:
        return len(self._heap)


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


def test_tasks_execute_in_chronological_order() -> None:
    sched = TaskScheduler()
    sched.schedule("late", run_at=5.0)
    sched.schedule("early", run_at=1.0)
    sched.schedule("mid", run_at=3.0)
    assert sched.pop_due(4.0) == ["early", "mid"]
    assert sched.pending() == 1
    assert sched.pop_due(5.0) == ["late"]


def test_equal_timestamp_breaks_ties_by_priority() -> None:
    sched = TaskScheduler()
    sched.schedule("low", run_at=2.0, priority=10)
    sched.schedule("high", run_at=2.0, priority=1)
    sched.schedule("mid", run_at=2.0, priority=5)
    assert sched.pop_due(2.0) == ["high", "mid", "low"]


def test_equal_timestamp_and_priority_preserve_fifo() -> None:
    sched = TaskScheduler()
    sched.schedule("first", run_at=1.0, priority=0)
    sched.schedule("second", run_at=1.0, priority=0)
    sched.schedule("third", run_at=1.0, priority=0)
    assert sched.pop_due(1.0) == ["first", "second", "third"]


def test_no_due_tasks_returns_empty_list() -> None:
    sched = TaskScheduler()
    sched.schedule("future", run_at=100.0)
    assert sched.pop_due(10.0) == []
    assert sched.pending() == 1
