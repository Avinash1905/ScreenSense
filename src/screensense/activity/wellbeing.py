"""Break-reminder engine and multi-day burnout risk heuristics."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Sequence


class ReminderLevel(str, Enum):
    """Urgency tier of a wellbeing nudge."""

    NONE = "none"
    INFO = "info"
    NUDGE = "nudge"
    URGENT = "urgent"


@dataclass(frozen=True)
class WellbeingSample:
    """Activity sample inspected for continuous strain and off-hours work."""

    timestamp: datetime
    duration_seconds: float
    is_idle: bool = False


@dataclass(frozen=True)
class WellbeingConfig:
    """Thresholds controlling break alerts and burnout risk scoring."""

    micro_break_after_seconds: float = 3000.0   # 50 minutes
    urgent_break_after_seconds: float = 5400.0  # 90 minutes
    min_break_reset_seconds: float = 300.0      # 5 minutes idle resets streak
    daily_overwork_hours: float = 9.0
    late_hour_start: int = 21
    early_hour_end: int = 6


@dataclass(frozen=True)
class BreakRecommendation:
    """Actionable break reminder derived from current continuous screen streak."""

    level: ReminderLevel
    continuous_minutes: float
    recommended_break_minutes: int
    message: str


@dataclass(frozen=True)
class BurnoutReport:
    """Multi-day strain and burnout risk evaluation."""

    risk_score: float
    risk_level: str
    overwork_days: int
    weekend_work_hours: float
    after_hours_minutes: float
    longest_unbroken_minutes: float
    avg_daily_hours: float
    signals: tuple[str, ...]
    break_reminder: BreakRecommendation


def _is_after_hours(ts: datetime, cfg: WellbeingConfig) -> bool:
    return ts.hour >= cfg.late_hour_start or ts.hour < cfg.early_hour_end


def _continuous_streaks(samples: Sequence[WellbeingSample], cfg: WellbeingConfig) -> list[float]:
    ordered = sorted(samples, key=lambda s: s.timestamp)
    streaks: list[float] = []
    current_active = 0.0
    current_idle = 0.0

    for sample in ordered:
        dur = max(0.0, sample.duration_seconds)
        if sample.is_idle:
            current_idle += dur
            if current_idle >= cfg.min_break_reset_seconds and current_active > 0:
                streaks.append(current_active)
                current_active = 0.0
        else:
            current_idle = 0.0
            current_active += dur

    if current_active > 0:
        streaks.append(current_active)
    return streaks


def evaluate_break_reminder(
    continuous_seconds: float,
    config: WellbeingConfig | None = None,
) -> BreakRecommendation:
    """Return a break recommendation for the current continuous active streak."""
    cfg = config or WellbeingConfig()
    mins = round(max(0.0, continuous_seconds) / 60.0, 1)
    if continuous_seconds >= cfg.urgent_break_after_seconds:
        return BreakRecommendation(
            level=ReminderLevel.URGENT,
            continuous_minutes=mins,
            recommended_break_minutes=15,
            message=f"You have been active for {mins:.0f}m without a reset break. Step away for 15 minutes.",
        )
    if continuous_seconds >= cfg.micro_break_after_seconds:
        return BreakRecommendation(
            level=ReminderLevel.NUDGE,
            continuous_minutes=mins,
            recommended_break_minutes=5,
            message=f"{mins:.0f}m continuous screen time. Take a 5-minute stretch and eye rest.",
        )
    if continuous_seconds >= cfg.micro_break_after_seconds * 0.65:
        return BreakRecommendation(
            level=ReminderLevel.INFO,
            continuous_minutes=mins,
            recommended_break_minutes=2,
            message=f"{mins:.0f}m focused so far. Plan a short pause soon.",
        )
    return BreakRecommendation(
        level=ReminderLevel.NONE,
        continuous_minutes=mins,
        recommended_break_minutes=0,
        message="Pacing looks healthy.",
    )


def analyze_wellbeing(
    samples: Sequence[WellbeingSample],
    config: WellbeingConfig | None = None,
) -> BurnoutReport:
    """Compute burnout risk score and break guidance from activity samples."""
    cfg = config or WellbeingConfig()
    if not samples:
        empty_break = evaluate_break_reminder(0.0, cfg)
        return BurnoutReport(0.0, "low", 0, 0.0, 0.0, 0.0, 0.0, (), empty_break)

    by_day: dict[date, float] = defaultdict(float)
    weekend_sec = 0.0
    after_hours_sec = 0.0

    for sample in samples:
        if sample.is_idle or sample.duration_seconds <= 0:
            continue
        day = sample.timestamp.date()
        by_day[day] += sample.duration_seconds
        if day.weekday() >= 5:
            weekend_sec += sample.duration_seconds
        if _is_after_hours(sample.timestamp, cfg):
            after_hours_sec += sample.duration_seconds

    streaks = _continuous_streaks(samples, cfg)
    latest_streak = streaks[-1] if streaks else 0.0
    longest_streak = max(streaks) if streaks else 0.0
    overwork_days = sum(1 for sec in by_day.values() if sec / 3600.0 > cfg.daily_overwork_hours)
    avg_daily_hrs = (sum(by_day.values()) / len(by_day) / 3600.0) if by_day else 0.0
    weekend_hrs = weekend_sec / 3600.0
    after_hrs_mins = after_hours_sec / 60.0

    signals: list[str] = []
    score = 0.0
    if overwork_days > 0:
        score += min(35.0, overwork_days * 12.0)
        signals.append(f"{overwork_days} day(s) exceeded {cfg.daily_overwork_hours:.1f}h active work")
    if after_hrs_mins >= 30.0:
        score += min(25.0, after_hrs_mins / 6.0)
        signals.append(f"{after_hrs_mins:.0f}m worked after hours")
    if weekend_hrs >= 1.0:
        score += min(20.0, weekend_hrs * 5.0)
        signals.append(f"{weekend_hrs:.1f}h worked during weekends")
    if longest_streak >= cfg.urgent_break_after_seconds:
        score += min(20.0, (longest_streak / 3600.0) * 8.0)
        signals.append(f"longest unbroken streak reached {longest_streak / 60.0:.0f}m")

    risk_score = round(min(100.0, score), 1)
    if risk_score >= 65.0:
        risk_level = "high"
    elif risk_score >= 35.0:
        risk_level = "moderate"
    else:
        risk_level = "low"

    reminder = evaluate_break_reminder(latest_streak, cfg)
    return BurnoutReport(
        risk_score=risk_score,
        risk_level=risk_level,
        overwork_days=overwork_days,
        weekend_work_hours=round(weekend_hrs, 2),
        after_hours_minutes=round(after_hrs_mins, 1),
        longest_unbroken_minutes=round(longest_streak / 60.0, 1),
        avg_daily_hours=round(avg_daily_hrs, 2),
        signals=tuple(signals),
        break_reminder=reminder,
    )
