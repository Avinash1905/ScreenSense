"""Composable time-range, app, domain, and metadata filters for memory entries."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from urllib.parse import urlparse

from .base import MemoryEntry, ensure_utc


class MemoryFilter(ABC):
    """Abstract composable predicate evaluated against a MemoryEntry."""

    @abstractmethod
    def matches(self, entry: MemoryEntry) -> bool:
        """Return True if entry satisfies this filter."""

    def __and__(self, other: MemoryFilter) -> CompositeFilter:
        return CompositeFilter(filters=(self, other), mode="all")

    def __or__(self, other: MemoryFilter) -> CompositeFilter:
        return CompositeFilter(filters=(self, other), mode="any")

    def __invert__(self) -> NotFilter:
        return NotFilter(inner=self)

    def apply(self, entries: Iterable[MemoryEntry]) -> list[MemoryEntry]:
        """Filter an iterable of entries preserving original order."""
        return [entry for entry in entries if self.matches(entry)]


@dataclass(frozen=True)
class TimeRangeFilter(MemoryFilter):
    """Matches entries captured within an inclusive UTC time window."""

    start: datetime | None = None
    end: datetime | None = None

    def __post_init__(self) -> None:
        if self.start is not None:
            object.__setattr__(self, "start", ensure_utc(self.start))
        if self.end is not None:
            object.__setattr__(self, "end", ensure_utc(self.end))
        if self.start and self.end and self.start > self.end:
            raise ValueError("start must not be after end")

    def matches(self, entry: MemoryEntry) -> bool:
        ts = ensure_utc(entry.captured_at)
        if self.start is not None and ts < self.start:
            return False
        if self.end is not None and ts > self.end:
            return False
        return True

    @classmethod
    def last_hours(cls, hours: float, now: datetime | None = None) -> TimeRangeFilter:
        """Create a filter spanning the trailing N hours."""
        if hours < 0:
            raise ValueError("hours must be non-negative")
        anchor = ensure_utc(now or datetime.now(tz=timezone.utc))
        return cls(start=anchor - timedelta(hours=hours), end=anchor)

    @classmethod
    def last_days(cls, days: float, now: datetime | None = None) -> TimeRangeFilter:
        """Create a filter spanning the trailing N days."""
        if days < 0:
            raise ValueError("days must be non-negative")
        return cls.last_hours(days * 24.0, now=now)


@dataclass(frozen=True)
class AppFilter(MemoryFilter):
    """Matches entries by application name using allow/deny lists."""

    include: frozenset[str] = frozenset()
    exclude: frozenset[str] = frozenset()
    substring_match: bool = False

    @classmethod
    def from_names(
        cls,
        include: Iterable[str] = (),
        exclude: Iterable[str] = (),
        substring_match: bool = False,
    ) -> AppFilter:
        return cls(
            include=frozenset(name.strip().lower() for name in include if name.strip()),
            exclude=frozenset(name.strip().lower() for name in exclude if name.strip()),
            substring_match=substring_match,
        )

    def _matches_set(self, target: str, names: frozenset[str]) -> bool:
        if self.substring_match:
            return any(name in target for name in names)
        return target in names

    def matches(self, entry: MemoryEntry) -> bool:
        app = entry.app_name.strip().lower()
        if self.exclude and self._matches_set(app, self.exclude):
            return False
        if self.include and not self._matches_set(app, self.include):
            return False
        return True


@dataclass(frozen=True)
class DomainFilter(MemoryFilter):
    """Matches entries whose URL belongs to one of the specified domains."""

    domains: frozenset[str]
    include_subdomains: bool = True

    @classmethod
    def from_domains(
        cls, domains: Iterable[str], include_subdomains: bool = True
    ) -> DomainFilter:
        cleaned = {d.strip().lower().lstrip(".") for d in domains if d.strip()}
        return cls(domains=frozenset(cleaned), include_subdomains=include_subdomains)

    def matches(self, entry: MemoryEntry) -> bool:
        if not entry.url:
            return False
        parsed = urlparse(entry.url if "://" in entry.url else f"https://{entry.url}")
        host = (parsed.hostname or "").lower()
        if not host:
            return False
        for domain in self.domains:
            if host == domain:
                return True
            if self.include_subdomains and host.endswith(f".{domain}"):
                return True
        return False


@dataclass(frozen=True)
class TagFilter(MemoryFilter):
    """Matches entries containing all or any required tags."""

    tags: frozenset[str]
    require_all: bool = True

    @classmethod
    def from_tags(cls, tags: Iterable[str], require_all: bool = True) -> TagFilter:
        return cls(
            tags=frozenset(t.strip().lower() for t in tags if t.strip()),
            require_all=require_all,
        )

    def matches(self, entry: MemoryEntry) -> bool:
        if not self.tags:
            return True
        entry_tags = {t.strip().lower() for t in entry.tags}
        if self.require_all:
            return self.tags.issubset(entry_tags)
        return bool(self.tags & entry_tags)


class RegexTextFilter(MemoryFilter):
    """Matches entry text or window title against a compiled regex pattern."""

    def __init__(self, pattern: str, ignore_case: bool = True, search_title: bool = True) -> None:
        flags = re.IGNORECASE if ignore_case else 0
        self._pattern = re.compile(pattern, flags)
        self._search_title = search_title

    def matches(self, entry: MemoryEntry) -> bool:
        if self._pattern.search(entry.text):
            return True
        if self._search_title and self._pattern.search(entry.window_title):
            return True
        return False


@dataclass(frozen=True)
class MetadataEqualsFilter(MemoryFilter):
    """Matches entries where specified metadata key-value pairs agree."""

    expected: Mapping[str, Any]

    def matches(self, entry: MemoryEntry) -> bool:
        return all(entry.metadata.get(key) == val for key, val in self.expected.items())


@dataclass(frozen=True)
class CompositeFilter(MemoryFilter):
    """Combines multiple filters using logical AND ('all') or OR ('any')."""

    filters: tuple[MemoryFilter, ...]
    mode: str = "all"

    def __post_init__(self) -> None:
        if self.mode not in ("all", "any"):
            raise ValueError("mode must be 'all' or 'any'")

    def matches(self, entry: MemoryEntry) -> bool:
        if not self.filters:
            return True
        if self.mode == "all":
            return all(flt.matches(entry) for flt in self.filters)
        return any(flt.matches(entry) for flt in self.filters)


@dataclass(frozen=True)
class NotFilter(MemoryFilter):
    """Logical negation of an inner MemoryFilter."""

    inner: MemoryFilter

    def matches(self, entry: MemoryEntry) -> bool:
        return not self.inner.matches(entry)


def build_filter(
    *,
    start: datetime | None = None,
    end: datetime | None = None,
    apps: Sequence[str] = (),
    excluded_apps: Sequence[str] = (),
    domains: Sequence[str] = (),
    tags: Sequence[str] = (),
    text_regex: str | None = None,
) -> MemoryFilter:
    """Convenience builder constructing a combined AND filter."""
    parts: list[MemoryFilter] = []
    if start is not None or end is not None:
        parts.append(TimeRangeFilter(start=start, end=end))
    if apps or excluded_apps:
        parts.append(AppFilter.from_names(include=apps, exclude=excluded_apps))
    if domains:
        parts.append(DomainFilter.from_domains(domains))
    if tags:
        parts.append(TagFilter.from_tags(tags))
    if text_regex:
        parts.append(RegexTextFilter(text_regex))
    return CompositeFilter(filters=tuple(parts), mode="all")
