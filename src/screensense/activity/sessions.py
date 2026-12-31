"""Activity event sessionization and per-app/category duration rollups."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Sequence


@dataclass(frozen=True)
class RawSample:
    """Minimal event sample accepted by the sessionizer."""

    timestamp: datetime
    app_name: str
    window_title: str = ""
    category: str = "other"
    duration_seconds: float = 0.0
    is_idle: bool = False


@dataclass(frozen=True)
class AppSession:
    """Contiguous stretch of activity in a single application."""

    app_name: str
    category: str
    start: datetime
    end: datetime
    duration_seconds: float
    event_count: int
    titles: tuple[str, ...]
    is_idle: bool = False

    @property
    def primary_title(self) -> str:
        return self.titles[0] if self.titles else ""


@dataclass(frozen=True)
class RollupEntry:
    """Aggregated duration statistics for an app or category key."""

    key: str
    total_seconds: float
    share_pct: float
    session_count: int
    avg_session_seconds: float
    longest_session_seconds: float


@dataclass(frozen=True)
class SessionConfig:
    """Parameters governing how samples merge into contiguous sessions."""

    max_gap_seconds: float = 120.0
    min_session_seconds: float = 1.0
    split_on_category_change: bool = True
    max_titles_per_session: int = 8


def _sample_end(sample: RawSample) -> datetime:
    return sample.timestamp + timedelta(seconds=max(0.0, sample.duration_seconds))


def _append_unique(target: list[str], value: str, limit: int) -> None:
    clean = value.strip()
    if clean and clean not in target and len(target) < limit:
        target.append(clean)


def build_sessions(samples: Iterable[RawSample], config: SessionConfig | None = None) -> list[AppSession]:
    """Merge ordered activity samples into contiguous `AppSession` blocks."""
    cfg = config or SessionConfig()
    ordered = sorted(samples, key=lambda s: s.timestamp)
    if not ordered:
        return []

    sessions: list[AppSession] = []
    cur_app = ordered[0].app_name or "unknown"
    cur_cat = ordered[0].category or "other"
    cur_idle = ordered[0].is_idle
    cur_start = ordered[0].timestamp
    cur_end = _sample_end(ordered[0])
    cur_count = 1
    cur_titles: list[str] = []
    _append_unique(cur_titles, ordered[0].window_title, cfg.max_titles_per_session)

    def _flush() -> None:
        duration = max(0.0, (cur_end - cur_start).total_seconds())
        if duration < cfg.min_session_seconds and cur_count == 1:
            duration = max(duration, cfg.min_session_seconds if ordered else 0.0)
        if duration >= cfg.min_session_seconds:
            sessions.append(
                AppSession(
                    app_name=cur_app,
                    category=cur_cat,
                    start=cur_start,
                    end=cur_end,
                    duration_seconds=round(duration, 3),
                    event_count=cur_count,
                    titles=tuple(cur_titles),
                    is_idle=cur_idle,
                )
            )

    for sample in ordered[1:]:
        app = sample.app_name or "unknown"
        cat = sample.category or "other"
        gap = (sample.timestamp - cur_end).total_seconds()
        same_app = app.lower() == cur_app.lower()
        same_cat = (cat == cur_cat) or not cfg.split_on_category_change
        same_idle = sample.is_idle == cur_idle

        if same_app and same_cat and same_idle and gap <= cfg.max_gap_seconds:
            sample_end = _sample_end(sample)
            if sample_end > cur_end:
                cur_end = sample_end
            cur_count += 1
            _append_unique(cur_titles, sample.window_title, cfg.max_titles_per_session)
        else:
            _flush()
            cur_app = app
            cur_cat = cat
            cur_idle = sample.is_idle
            cur_start = sample.timestamp
            cur_end = _sample_end(sample)
            cur_count = 1
            cur_titles = []
            _append_unique(cur_titles, sample.window_title, cfg.max_titles_per_session)

    _flush()
    return sessions


def _compute_rollup(sessions: Sequence[AppSession], key_fn, include_idle: bool) -> list[RollupEntry]:
    active = [s for s in sessions if include_idle or not s.is_idle]
    buckets: dict[str, list[float]] = defaultdict(list)
    for session in active:
        buckets[key_fn(session)].append(session.duration_seconds)

    grand_total = sum(sum(vals) for vals in buckets.values())
    if grand_total <= 0.0:
        return []

    entries: list[RollupEntry] = []
    for key, durations in buckets.items():
        total = sum(durations)
        count = len(durations)
        entries.append(
            RollupEntry(
                key=key,
                total_seconds=round(total, 3),
                share_pct=round((total / grand_total) * 100.0, 2),
                session_count=count,
                avg_session_seconds=round(total / count, 3),
                longest_session_seconds=round(max(durations), 3),
            )
        )
    entries.sort(key=lambda e: (-e.total_seconds, e.key))
    return entries


def rollup_by_app(sessions: Sequence[AppSession], include_idle: bool = False) -> list[RollupEntry]:
    """Compute ranked duration rollup grouped by application name."""
    return _compute_rollup(sessions, key_fn=lambda s: s.app_name, include_idle=include_idle)


def rollup_by_category(sessions: Sequence[AppSession], include_idle: bool = False) -> list[RollupEntry]:
    """Compute ranked duration rollup grouped by activity category."""
    return _compute_rollup(sessions, key_fn=lambda s: s.category, include_idle=include_idle)


def top_sessions(
    sessions: Sequence[AppSession],
    limit: int = 10,
    include_idle: bool = False,
) -> list[AppSession]:
    """Return the longest sessions sorted descending by duration."""
    filtered = [s for s in sessions if include_idle or not s.is_idle]
    filtered.sort(key=lambda s: s.duration_seconds, reverse=True)
    return filtered[: max(1, limit)]
