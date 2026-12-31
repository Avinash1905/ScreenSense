"""Daily activity digest Markdown generator for ScreenSense."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from urllib.parse import urlparse


@dataclass(frozen=True)
class ActivitySample:
    """Captured timeline activity unit used to compile a daily digest."""

    timestamp: datetime
    app_name: str
    window_title: str = ""
    url: str = ""
    duration_seconds: float = 60.0
    summary: str = ""
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.duration_seconds < 0:
            raise ValueError("duration_seconds must be non-negative")
        if self.timestamp.tzinfo is None:
            object.__setattr__(self, "timestamp", self.timestamp.replace(tzinfo=timezone.utc))
        else:
            object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))


@dataclass(frozen=True)
class DigestConfig:
    """Formatting and aggregation options for DailyDigestGenerator."""

    top_apps: int = 8
    top_domains: int = 6
    max_highlights: int = 10
    include_hourly_chart: bool = True
    focus_gap_seconds: float = 300.0


@dataclass(frozen=True)
class DailyDigestStats:
    """Numeric summary bundled alongside the generated Markdown report."""

    digest_date: date
    sample_count: int
    total_active_minutes: float
    longest_focus_app: str
    longest_focus_minutes: float
    app_minutes: tuple[tuple[str, float], ...]
    top_domains: tuple[tuple[str, int], ...]
    hourly_counts: dict[int, int]


def _format_duration(minutes: float) -> str:
    total = max(0, int(round(minutes)))
    hours, rem = divmod(total, 60)
    if hours and rem:
        return f"{hours}h {rem}m"
    if hours:
        return f"{hours}h"
    return f"{rem}m"


def _extract_domain(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    return (parsed.hostname or "").lower()


def _longest_focus_streak(
    samples: Sequence[ActivitySample],
    gap_seconds: float,
) -> tuple[str, float]:
    if not samples:
        return "", 0.0
    ordered = sorted(samples, key=lambda s: s.timestamp)
    best_app = ordered[0].app_name or "Unknown"
    best_secs = ordered[0].duration_seconds

    cur_app = best_app
    cur_secs = ordered[0].duration_seconds
    prev_ts = ordered[0].timestamp

    for sample in ordered[1:]:
        app = sample.app_name or "Unknown"
        gap = (sample.timestamp - prev_ts).total_seconds()
        if app == cur_app and gap <= gap_seconds:
            cur_secs += sample.duration_seconds
        else:
            cur_app = app
            cur_secs = sample.duration_seconds
        if cur_secs > best_secs:
            best_secs = cur_secs
            best_app = cur_app
        prev_ts = sample.timestamp

    return best_app, best_secs / 60.0


def _ascii_bar(value: int, max_value: int, width: int = 20) -> str:
    if max_value <= 0 or value <= 0:
        return ""
    filled = max(1, int(round((value / max_value) * width)))
    return "#" * filled


class DailyDigestGenerator:
    """Compiles daily ActivitySample records into clean Markdown summaries."""

    def __init__(self, config: DigestConfig | None = None) -> None:
        self.config = config or DigestConfig()

    def summarize(
        self,
        digest_date: date,
        samples: Iterable[ActivitySample],
    ) -> tuple[DailyDigestStats, list[str]]:
        """Filter samples for ``digest_date`` and compute aggregate statistics."""
        day_samples = sorted(
            (s for s in samples if s.timestamp.date() == digest_date),
            key=lambda s: s.timestamp,
        )
        app_secs: dict[str, float] = {}
        domain_counts: Counter[str] = Counter()
        hourly: dict[int, int] = {}
        highlights: list[str] = []
        seen_highlights: set[str] = set()

        for sample in day_samples:
            app = sample.app_name.strip() or "Unknown"
            app_secs[app] = app_secs.get(app, 0.0) + sample.duration_seconds
            domain = _extract_domain(sample.url)
            if domain:
                domain_counts[domain] += 1
            hour = sample.timestamp.hour
            hourly[hour] = hourly.get(hour, 0) + 1
            note = sample.summary.strip() or sample.window_title.strip()
            if note and note.lower() not in seen_highlights and len(highlights) < self.config.max_highlights:
                seen_highlights.add(note.lower())
                stamp = sample.timestamp.strftime("%H:%M")
                highlights.append(f"- `{stamp}` **{app}** — {note}")

        total_minutes = sum(app_secs.values()) / 60.0
        top_apps = sorted(
            ((name, round(secs / 60.0, 2)) for name, secs in app_secs.items()),
            key=lambda pair: (pair[1], pair[0]),
            reverse=True,
        )[: self.config.top_apps]
        focus_app, focus_mins = _longest_focus_streak(day_samples, self.config.focus_gap_seconds)

        stats = DailyDigestStats(
            digest_date=digest_date,
            sample_count=len(day_samples),
            total_active_minutes=round(total_minutes, 2),
            longest_focus_app=focus_app,
            longest_focus_minutes=round(focus_mins, 2),
            app_minutes=tuple(top_apps),
            top_domains=tuple(domain_counts.most_common(self.config.top_domains)),
            hourly_counts=hourly,
        )
        return stats, highlights

    def render_markdown(
        self,
        digest_date: date,
        samples: Iterable[ActivitySample],
    ) -> str:
        """Render a complete Markdown daily digest for ``digest_date``."""
        stats, highlights = self.summarize(digest_date, samples)
        lines: list[str] = [
            f"# ScreenSense Daily Digest — {digest_date.isoformat()}",
            "",
        ]
        if stats.sample_count == 0:
            lines.append("_No screen activity recorded for this date._")
            return "\n".join(lines) + "\n"

        lines.extend(
            [
                "## Summary",
                f"- **Active time:** {_format_duration(stats.total_active_minutes)} ({stats.sample_count} samples)",
                f"- **Longest focus streak:** {stats.longest_focus_app} ({_format_duration(stats.longest_focus_minutes)})",
                "",
                "## Time by Application",
                "| Application | Duration | Share |",
                "| --- | ---: | ---: |",
            ]
        )
        total = stats.total_active_minutes or 1.0
        for app, mins in stats.app_minutes:
            share = (mins / total) * 100.0
            lines.append(f"| {app} | {_format_duration(mins)} | {share:.1f}% |")

        if stats.top_domains:
            lines.extend(["", "## Top Domains"])
            for domain, count in stats.top_domains:
                lines.append(f"- `{domain}` ({count} visits)")

        if self.config.include_hourly_chart and stats.hourly_counts:
            peak = max(stats.hourly_counts.values())
            lines.extend(["", "## Hourly Activity", "```text"])
            for hour in sorted(stats.hourly_counts):
                count = stats.hourly_counts[hour]
                lines.append(f"{hour:02d}:00 | {_ascii_bar(count, peak)} ({count})")
            lines.append("```")

        if highlights:
            lines.extend(["", "## Highlights"])
            lines.extend(highlights)

        return "\n".join(lines) + "\n"
