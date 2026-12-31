"""Core protocols, dataclasses, and base tracker for activity analytics."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Iterable, Mapping, Protocol, Sequence, runtime_checkable


class ActivityCategory(str, Enum):
    """Canonical high-level work and attention categories."""

    CODING = "coding"
    TERMINAL = "terminal"
    DOCUMENTATION = "documentation"
    COMMUNICATION = "communication"
    MEETING = "meeting"
    BROWSING = "browsing"
    DESIGN = "design"
    PLANNING = "planning"
    MEDIA = "media"
    SOCIAL = "social"
    IDLE = "idle"
    SYSTEM = "system"
    OTHER = "other"


def ensure_utc(ts: datetime) -> datetime:
    """Normalize a datetime to UTC; naive timestamps are treated as UTC."""
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


@dataclass(frozen=True)
class ActivityEvent:
    """Discrete observed user-activity sample captured by ScreenSense."""

    timestamp: datetime
    app_name: str
    window_title: str = ""
    duration_seconds: float = 0.0
    category: ActivityCategory = ActivityCategory.OTHER
    is_idle: bool = False
    url: str = ""
    project: str = ""
    metadata: Mapping[str, str | int | float | bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "timestamp", ensure_utc(self.timestamp))
        object.__setattr__(self, "duration_seconds", max(0.0, float(self.duration_seconds)))

    @property
    def end_time(self) -> datetime:
        from datetime import timedelta

        return self.timestamp + timedelta(seconds=self.duration_seconds)

    def to_dict(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "app_name": self.app_name,
            "window_title": self.window_title,
            "duration_seconds": self.duration_seconds,
            "category": self.category.value,
            "is_idle": self.is_idle,
            "url": self.url,
            "project": self.project,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class ActivityWindow:
    """Closed-open UTC interval describing an analytical slice."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        s = ensure_utc(self.start)
        e = ensure_utc(self.end)
        if e < s:
            raise ValueError("ActivityWindow end must not precede start")
        object.__setattr__(self, "start", s)
        object.__setattr__(self, "end", e)

    @property
    def duration_seconds(self) -> float:
        return (self.end - self.start).total_seconds()

    def contains(self, ts: datetime) -> bool:
        norm = ensure_utc(ts)
        return self.start <= norm < self.end


@runtime_checkable
class ActivityTracker(Protocol):
    """Protocol implemented by all ScreenSense activity recorders."""

    def record(self, event: ActivityEvent) -> None:
        """Persist a single activity event."""

    def query(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        include_idle: bool = True,
    ) -> list[ActivityEvent]:
        """Return events falling within `[start, end)` ordered by timestamp."""

    def total_seconds(self, category: ActivityCategory | None = None, include_idle: bool = False) -> float:
        """Sum recorded duration optionally filtered by category and idle flag."""


class BaseActivityTracker(ABC):
    """Abstract helper supplying common query and aggregation conveniences."""

    @abstractmethod
    def record(self, event: ActivityEvent) -> None:
        """Store an event in the backing sink."""

    @abstractmethod
    def query(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        include_idle: bool = True,
    ) -> list[ActivityEvent]:
        """Fetch recorded events matching optional bounds."""

    def record_many(self, events: Iterable[ActivityEvent]) -> int:
        count = 0
        for event in events:
            self.record(event)
            count += 1
        return count

    def total_seconds(self, category: ActivityCategory | None = None, include_idle: bool = False) -> float:
        events = self.query(include_idle=include_idle)
        if category is not None:
            events = [ev for ev in events if ev.category == category]
        return round(sum(ev.duration_seconds for ev in events), 3)

    def duration_by_category(self, include_idle: bool = False) -> dict[str, float]:
        totals: dict[str, float] = {}
        for ev in self.query(include_idle=include_idle):
            key = ev.category.value
            totals[key] = round(totals.get(key, 0.0) + ev.duration_seconds, 3)
        return totals

    def duration_by_app(self, include_idle: bool = False) -> dict[str, float]:
        totals: dict[str, float] = {}
        for ev in self.query(include_idle=include_idle):
            key = ev.app_name or "unknown"
            totals[key] = round(totals.get(key, 0.0) + ev.duration_seconds, 3)
        return totals


class InMemoryActivityTracker(BaseActivityTracker):
    """Simple bounded in-memory tracker suitable for pipelines and tests."""

    def __init__(self, max_events: int = 50_000) -> None:
        if max_events < 1:
            raise ValueError("max_events must be positive")
        self._max_events = max_events
        self._events: list[ActivityEvent] = []

    def record(self, event: ActivityEvent) -> None:
        self._events.append(event)
        if len(self._events) > self._max_events:
            overflow = len(self._events) - self._max_events
            del self._events[:overflow]

    def query(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        include_idle: bool = True,
    ) -> list[ActivityEvent]:
        s = ensure_utc(start) if start is not None else None
        e = ensure_utc(end) if end is not None else None
        result = [
            ev
            for ev in self._events
            if (include_idle or not ev.is_idle)
            and (s is None or ev.timestamp >= s)
            and (e is None or ev.timestamp < e)
        ]
        result.sort(key=lambda ev: ev.timestamp)
        return result

    def clear(self) -> None:
        self._events.clear()

    def snapshot(self) -> tuple[ActivityEvent, ...]:
        return tuple(sorted(self._events, key=lambda ev: ev.timestamp))

    def __len__(self) -> int:
        return len(self._events)


def filter_events_by_apps(events: Sequence[ActivityEvent], app_names: Iterable[str]) -> list[ActivityEvent]:
    """Filter events whose app name matches any value case-insensitively."""
    targets = {name.strip().lower() for name in app_names if name.strip()}
    return [ev for ev in events if ev.app_name.strip().lower() in targets]
