"""Daily activity goal evaluation and consecutive streak calculator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Mapping, Sequence


class GoalOperator(str, Enum):
    """Comparison rule determining whether a daily metric satisfies a goal."""

    AT_LEAST = "at_least"
    AT_MOST = "at_most"


@dataclass(frozen=True)
class ActivityGoal:
    """Definition of a recurring daily focus or discipline goal."""

    goal_id: str
    title: str
    metric_key: str
    target_value: float
    operator: GoalOperator = GoalOperator.AT_LEAST
    unit: str = "minutes"

    def evaluate(self, actual_value: float) -> bool:
        if self.operator == GoalOperator.AT_LEAST:
            return actual_value >= self.target_value
        return actual_value <= self.target_value

    def progress_pct(self, actual_value: float) -> float:
        if self.target_value <= 0:
            return 100.0 if self.evaluate(actual_value) else 0.0
        if self.operator == GoalOperator.AT_LEAST:
            return round(min(100.0, max(0.0, (actual_value / self.target_value) * 100.0)), 1)
        if actual_value <= self.target_value:
            return 100.0
        over = actual_value - self.target_value
        return round(max(0.0, 100.0 - (over / self.target_value) * 100.0), 1)


@dataclass(frozen=True)
class DayGoalStatus:
    """Result of evaluating one goal on a single calendar date."""

    day: date
    actual_value: float
    target_value: float
    met: bool
    progress_pct: float


@dataclass(frozen=True)
class GoalStreakReport:
    """Full streak and completion summary for an `ActivityGoal`."""

    goal: ActivityGoal
    current_streak: int
    longest_streak: int
    days_met: int
    total_days: int
    completion_rate: float
    latest_status: DayGoalStatus | None
    history: tuple[DayGoalStatus, ...]


def _compute_streaks(statuses: Sequence[DayGoalStatus]) -> tuple[int, int]:
    """Compute `(current_streak, longest_streak)` requiring contiguous calendar days."""
    if not statuses:
        return (0, 0)
    ordered = sorted(statuses, key=lambda s: s.day)
    longest = 0
    running = 0
    prev_day: date | None = None

    for status in ordered:
        if not status.met:
            running = 0
            prev_day = status.day
            continue
        if prev_day is not None and (status.day - prev_day) == timedelta(days=1) and running > 0:
            running += 1
        else:
            running = 1
        if running > longest:
            longest = running
        prev_day = status.day

    current = 0
    expected: date | None = None
    for status in reversed(ordered):
        if not status.met:
            break
        if expected is None or status.day == expected:
            current += 1
            expected = status.day - timedelta(days=1)
        else:
            break
    return (current, longest)


def evaluate_goal(
    goal: ActivityGoal,
    daily_metrics: Mapping[date, Mapping[str, float]],
    default_value: float = 0.0,
) -> GoalStreakReport:
    """Evaluate a goal across recorded daily metric dictionaries."""
    if not daily_metrics:
        return GoalStreakReport(goal, 0, 0, 0, 0, 0.0, None, ())

    history: list[DayGoalStatus] = []
    for day in sorted(daily_metrics):
        actual = float(daily_metrics[day].get(goal.metric_key, default_value))
        history.append(
            DayGoalStatus(
                day=day,
                actual_value=round(actual, 2),
                target_value=goal.target_value,
                met=goal.evaluate(actual),
                progress_pct=goal.progress_pct(actual),
            )
        )

    current_streak, longest_streak = _compute_streaks(history)
    days_met = sum(1 for item in history if item.met)
    total_days = len(history)
    rate = days_met / total_days if total_days > 0 else 0.0

    return GoalStreakReport(
        goal=goal,
        current_streak=current_streak,
        longest_streak=longest_streak,
        days_met=days_met,
        total_days=total_days,
        completion_rate=round(rate, 4),
        latest_status=history[-1],
        history=tuple(history),
    )


def evaluate_goal_suite(
    goals: Sequence[ActivityGoal],
    daily_metrics: Mapping[date, Mapping[str, float]],
) -> dict[str, GoalStreakReport]:
    """Evaluate multiple goals and return reports keyed by `goal_id`."""
    return {goal.goal_id: evaluate_goal(goal, daily_metrics) for goal in goals}


def overall_completion_rate(reports: Mapping[str, GoalStreakReport]) -> float:
    """Average completion rate across all evaluated goal reports."""
    if not reports:
        return 0.0
    return round(sum(r.completion_rate for r in reports.values()) / len(reports), 4)
