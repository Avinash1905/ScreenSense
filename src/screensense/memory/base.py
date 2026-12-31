"""Core interfaces and data models for ScreenSense timeline memory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import math
from typing import Any, Protocol, runtime_checkable


class MemoryError(Exception):
    """Base exception raised by timeline memory operations."""


class MemoryValidationError(MemoryError):
    """Raised when a memory entry or query fails validation."""


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(tz=timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime object to UTC timezone."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class MemoryEntry:
    """Represents an indexed OCR snippet associated with a captured frame."""

    entry_id: str
    frame_id: str
    captured_at: datetime
    text: str
    app_name: str = ""
    window_title: str = ""
    url: str = ""
    tags: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.entry_id.strip():
            raise MemoryValidationError("entry_id must be a non-empty string")
        if not self.frame_id.strip():
            raise MemoryValidationError("frame_id must be a non-empty string")
        object.__setattr__(self, "captured_at", ensure_utc(self.captured_at))
        if not isinstance(self.tags, tuple):
            object.__setattr__(self, "tags", tuple(str(t) for t in self.tags))

    def content_hash(self) -> str:
        """Compute a stable SHA-256 digest of the entry text and source frame."""
        payload = f"{self.frame_id}\x00{self.captured_at.isoformat()}\x00{self.text}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entry to a JSON-compatible dictionary."""
        return {
            "entry_id": self.entry_id,
            "frame_id": self.frame_id,
            "captured_at": self.captured_at.isoformat(),
            "text": self.text,
            "app_name": self.app_name,
            "window_title": self.window_title,
            "url": self.url,
            "tags": list(self.tags),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MemoryEntry:
        """Deserialize a MemoryEntry from a mapping."""
        raw_ts = data["captured_at"]
        ts = datetime.fromisoformat(raw_ts) if isinstance(raw_ts, str) else raw_ts
        return cls(
            entry_id=str(data["entry_id"]),
            frame_id=str(data["frame_id"]),
            captured_at=ts,
            text=str(data.get("text", "")),
            app_name=str(data.get("app_name", "")),
            window_title=str(data.get("window_title", "")),
            url=str(data.get("url", "")),
            tags=tuple(str(t) for t in data.get("tags", ())),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class MemoryQuery:
    """Parameters describing a timeline memory lookup."""

    text: str
    top_k: int = 10
    start_time: datetime | None = None
    end_time: datetime | None = None
    apps: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    min_score: float = 0.0

    def __post_init__(self) -> None:
        if self.top_k <= 0:
            raise MemoryValidationError("top_k must be greater than zero")
        if math.isnan(self.min_score):
            raise MemoryValidationError("min_score must not be NaN")
        if self.start_time is not None:
            object.__setattr__(self, "start_time", ensure_utc(self.start_time))
        if self.end_time is not None:
            object.__setattr__(self, "end_time", ensure_utc(self.end_time))
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        ):
            raise MemoryValidationError("start_time must not exceed end_time")


@dataclass(frozen=True)
class MemorySearchResult:
    """Scored search result pointing to a MemoryEntry."""

    entry: MemoryEntry
    score: float
    rank: int = 0
    source: str = "memory"
    highlights: tuple[str, ...] = ()


@dataclass(frozen=True)
class MemoryStats:
    """Aggregate statistics describing a memory store."""

    entry_count: int
    unique_frames: int
    total_chars: int
    earliest_at: datetime | None
    latest_at: datetime | None


@runtime_checkable
class MemoryStore(Protocol):
    """Protocol implemented by all timeline memory stores."""

    def add(self, entry: MemoryEntry) -> None: ...
    def add_many(self, entries: Iterable[MemoryEntry]) -> int: ...
    def get(self, entry_id: str) -> MemoryEntry | None: ...
    def delete(self, entry_id: str) -> bool: ...
    def search(self, query: MemoryQuery) -> list[MemorySearchResult]: ...
    def stats(self) -> MemoryStats: ...


class BaseMemoryStore(ABC):
    """Abstract base class providing shared validation and batch helpers."""

    def add_many(self, entries: Iterable[MemoryEntry]) -> int:
        count = 0
        for entry in entries:
            self.add(entry)
            count += 1
        return count

    @abstractmethod
    def add(self, entry: MemoryEntry) -> None:
        """Insert or update a single memory entry."""

    @abstractmethod
    def get(self, entry_id: str) -> MemoryEntry | None:
        """Fetch an entry by its identifier."""

    @abstractmethod
    def delete(self, entry_id: str) -> bool:
        """Delete an entry by its identifier, returning True if removed."""

    @abstractmethod
    def search(self, query: MemoryQuery) -> list[MemorySearchResult]:
        """Search stored entries matching the given query."""

    @abstractmethod
    def stats(self) -> MemoryStats:
        """Compute summary statistics over stored entries."""

    @staticmethod
    def matches_basic_filters(entry: MemoryEntry, query: MemoryQuery) -> bool:
        """Check whether an entry satisfies time, app, and tag constraints."""
        if query.start_time and entry.captured_at < query.start_time:
            return False
        if query.end_time and entry.captured_at > query.end_time:
            return False
        if query.apps:
            app_lower = entry.app_name.lower()
            if not any(app_lower == a.lower() for a in query.apps):
                return False
        if query.tags:
            entry_tags = {t.lower() for t in entry.tags}
            if not all(t.lower() in entry_tags for t in query.tags):
                return False
        return True


class InMemoryTimelineStore(BaseMemoryStore):
    """Reference in-memory timeline store with token-overlap scoring."""

    def __init__(self) -> None:
        self._entries: dict[str, MemoryEntry] = {}

    def add(self, entry: MemoryEntry) -> None:
        self._entries[entry.entry_id] = entry

    def get(self, entry_id: str) -> MemoryEntry | None:
        return self._entries.get(entry_id)

    def delete(self, entry_id: str) -> bool:
        return self._entries.pop(entry_id, None) is not None

    def list_entries(self) -> Sequence[MemoryEntry]:
        """Return entries ordered chronologically by capture time."""
        return sorted(self._entries.values(), key=lambda item: item.captured_at)

    def search(self, query: MemoryQuery) -> list[MemorySearchResult]:
        terms = [t for t in query.text.lower().split() if t]
        scored: list[tuple[float, MemoryEntry]] = []
        for entry in self._entries.values():
            if not self.matches_basic_filters(entry, query):
                continue
            haystack = f"{entry.window_title} {entry.app_name} {entry.text}".lower()
            if not terms:
                score = 1.0
            else:
                matched = sum(1 for term in terms if term in haystack)
                score = matched / len(terms)
            if score >= query.min_score and (score > 0.0 or not terms):
                scored.append((score, entry))
        scored.sort(key=lambda pair: (pair[0], pair[1].captured_at), reverse=True)
        return [
            MemorySearchResult(entry=entry, score=score, rank=idx + 1, source="in_memory")
            for idx, (score, entry) in enumerate(scored[: query.top_k])
        ]

    def stats(self) -> MemoryStats:
        if not self._entries:
            return MemoryStats(0, 0, 0, None, None)
        values = list(self._entries.values())
        frames = {e.frame_id for e in values}
        timestamps = [e.captured_at for e in values]
        return MemoryStats(
            entry_count=len(values),
            unique_frames=len(frames),
            total_chars=sum(len(e.text) for e in values),
            earliest_at=min(timestamps),
            latest_at=max(timestamps),
        )
