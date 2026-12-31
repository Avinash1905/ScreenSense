"""Daily and weekly time summary builders with markdown digest formatting."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Sequence


@dataclass(frozen=True)
class SummaryEntry:
    """Activity record consumed by daily and weekly summary builders."""

    timestamp: datetime
    duration_seconds: float
    app_name: str
    category: str = "other"
    project: str = "unassigned"
    is_idle: bool = False


@dataclass(frozen=True)
class DailySummary:
    """Aggregated activity totals for a single calendar date."""

    day: date
    active_seconds: float
    idle_seconds: float
    first_seen: datetime | None
    last_seen: datetime | None
    by_category: dict[str, float]
    by_app: dict[str, float]
    by_project: dict[str, float]
    peak_hour: int | None
    event_count: int


@dataclass(frozen=True)
class WeeklySummary:
    """Aggregated activity totals for an ISO calendar week."""

    iso_year: int
    iso_week: int
    start_day: date
    end_day: date
    active_days: int
    total_active_seconds: float
    total_idle_seconds: float
    avg_daily_active_seconds: float
    by_category: dict[str, float]
    by_project: dict[str, float]
    top_apps: tuple[tuple[str, float], ...]
    daily_breakdown: tuple[DailySummary, ...]


def _sorted_round(mapping: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in sorted(mapping.items(), key=lambda kv: kv[1], reverse=True)}


def _format_duration(seconds: float) -> str:
    total_min = int(round(max(0.0, seconds) / 60.0))
    hours, mins = divmod(total_min, 60)
    if hours > 0:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m"


def build_daily_summary(day: date, entries: Iterable[SummaryEntry]) -> DailySummary:
    """Aggregate activity entries for a single calendar day."""
    by_cat: dict[str, float] = defaultdict(float)
    by_app: dict[str, float] = defaultdict(float)
    by_proj: dict[str, float] = defaultdict(float)
    by_hour: dict[int, float] = defaultdict(float)

    active_sec = 0.0
    idle_sec = 0.0
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    count = 0

    for entry in entries:
        dur = max(0.0, entry.duration_seconds)
        count += 1
        if first_seen is None or entry.timestamp < first_seen:
            first_seen = entry.timestamp
        if last_seen is None or entry.timestamp > last_seen:
            last_seen = entry.timestamp
        if entry.is_idle:
            idle_sec += dur
            continue
        active_sec += dur
        by_cat[entry.category or "other"] += dur
        by_app[entry.app_name or "unknown"] += dur
        by_proj[entry.project or "unassigned"] += dur
        by_hour[entry.timestamp.hour] += dur

    peak_hour = max(by_hour, key=by_hour.__getitem__) if by_hour else None
    return DailySummary(
        day=day,
        active_seconds=round(active_sec, 2),
        idle_seconds=round(idle_sec, 2),
        first_seen=first_seen,
        last_seen=last_seen,
        by_category=_sorted_round(by_cat),
        by_app=_sorted_round(by_app),
        by_project=_sorted_round(by_proj),
        peak_hour=peak_hour,
        event_count=count,
    )


def build_daily_summaries(entries: Iterable[SummaryEntry]) -> list[DailySummary]:
    """Group entries by calendar date and return chronologically ordered summaries."""
    grouped: dict[date, list[SummaryEntry]] = defaultdict(list)
    for entry in entries:
        grouped[entry.timestamp.date()].append(entry)
    return [build_daily_summary(day, grouped[day]) for day in sorted(grouped)]


def build_weekly_summaries(entries: Iterable[SummaryEntry]) -> list[WeeklySummary]:
    """Group daily summaries into ISO calendar weeks."""
    dailies = build_daily_summaries(entries)
    by_week: dict[tuple[int, int], list[DailySummary]] = defaultdict(list)
    for summary in dailies:
        iso = summary.day.isocalendar()
        by_week[(iso.year, iso.week)].append(summary)

    weekly_list: list[WeeklySummary] = []
    for (iso_year, iso_week) in sorted(by_week):
        week_days = by_week[(iso_year, iso_week)]
        cat_totals: dict[str, float] = defaultdict(float)
        app_totals: dict[str, float] = defaultdict(float)
        proj_totals: dict[str, float] = defaultdict(float)
        total_active = 0.0
        total_idle = 0.0

        for ds in week_days:
            total_active += ds.active_seconds
            total_idle += ds.idle_seconds
            for k, v in ds.by_category.items():
                cat_totals[k] += v
            for k, v in ds.by_app.items():
                app_totals[k] += v
            for k, v in ds.by_project.items():
                proj_totals[k] += v

        active_days = sum(1 for ds in week_days if ds.active_seconds > 0)
        avg_daily = total_active / active_days if active_days > 0 else 0.0
        top_apps = tuple(sorted(((k, round(v, 2)) for k, v in app_totals.items()), key=lambda kv: kv[1], reverse=True)[:5])

        weekly_list.append(
            WeeklySummary(
                iso_year=iso_year,
                iso_week=iso_week,
                start_day=week_days[0].day,
                end_day=week_days[-1].day,
                active_days=active_days,
                total_active_seconds=round(total_active, 2),
                total_idle_seconds=round(total_idle, 2),
                avg_daily_active_seconds=round(avg_daily, 2),
                by_category=_sorted_round(cat_totals),
                by_project=_sorted_round(proj_totals),
                top_apps=top_apps,
                daily_breakdown=tuple(week_days),
            )
        )
    return weekly_list


def format_daily_markdown(summary: DailySummary, top_n: int = 5) -> str:
    """Render a concise markdown digest for a `DailySummary`."""
    lines = [
        f"## Activity Summary — {summary.day.isoformat()}",
        f"- **Active:** {_format_duration(summary.active_seconds)}",
        f"- **Idle:** {_format_duration(summary.idle_seconds)}",
    ]
    if summary.peak_hour is not None:
        lines.append(f"- **Peak hour:** {summary.peak_hour:02d}:00")
    if summary.by_category:
        lines.append("\n### Categories")
        for cat, sec in list(summary.by_category.items())[:top_n]:
            lines.append(f"- {cat}: {_format_duration(sec)}")
    if summary.by_app:
        lines.append("\n### Top Apps")
        for app, sec in list(summary.by_app.items())[:top_n]:
            lines.append(f"- {app}: {_format_duration(sec)}")
    return "\n".join(lines)


def format_weekly_markdown(summary: WeeklySummary) -> str:
    """Render a concise markdown digest for a `WeeklySummary`."""
    lines = [
        f"## Weekly Summary — {summary.iso_year}-W{summary.iso_week:02d} ({summary.start_day} to {summary.end_day})",
        f"- **Active days:** {summary.active_days}",
        f"- **Total active:** {_format_duration(summary.total_active_seconds)}",
        f"- **Daily average:** {_format_duration(summary.avg_daily_active_seconds)}",
    ]
    if summary.top_apps:
        lines.append("\n### Top Apps")
        for app, sec in summary.top_apps:
            lines.append(f"- {app}: {_format_duration(sec)}")
    return "\n".join(lines)
