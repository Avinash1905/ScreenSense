"""Incremental index compaction, deduplication, and retention maintenance."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re

from .base import MemoryEntry, MemoryStore, ensure_utc

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def text_shingles(text: str, shingle_size: int = 3) -> frozenset[str]:
    """Generate lowercase word shingles for near-duplicate similarity checks."""
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return frozenset()
    if len(tokens) <= shingle_size:
        return frozenset({" ".join(tokens)})
    return frozenset(
        " ".join(tokens[idx : idx + shingle_size])
        for idx in range(len(tokens) - shingle_size + 1)
    )


def jaccard_similarity(left: frozenset[str], right: frozenset[str]) -> float:
    """Compute Jaccard similarity between two shingle sets."""
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    intersection = len(left & right)
    union = len(left | right)
    return intersection / union if union else 0.0


@dataclass(frozen=True)
class CompactionPolicy:
    """Rules governing memory index compaction."""

    max_age_days: float | None = 90.0
    deduplicate_exact: bool = True
    near_dup_threshold: float | None = 0.92
    shingle_size: int = 3
    max_entries: int | None = None
    keep_newest_on_duplicate: bool = True
    dry_run: bool = False

    def __post_init__(self) -> None:
        if self.max_age_days is not None and self.max_age_days < 0:
            raise ValueError("max_age_days must be non-negative")
        if self.near_dup_threshold is not None and not 0.0 < self.near_dup_threshold <= 1.0:
            raise ValueError("near_dup_threshold must be in (0.0, 1.0]")
        if self.shingle_size < 1:
            raise ValueError("shingle_size must be >= 1")
        if self.max_entries is not None and self.max_entries < 0:
            raise ValueError("max_entries must be non-negative")


@dataclass(frozen=True)
class CompactionPlan:
    """Computed keep/evict decisions before applying mutations."""

    kept_ids: tuple[str, ...]
    expired_ids: tuple[str, ...]
    exact_duplicate_ids: tuple[str, ...]
    near_duplicate_ids: tuple[str, ...]
    overflow_ids: tuple[str, ...]

    @property
    def all_removed_ids(self) -> tuple[str, ...]:
        return (
            self.expired_ids
            + self.exact_duplicate_ids
            + self.near_duplicate_ids
            + self.overflow_ids
        )


@dataclass(frozen=True)
class CompactionReport:
    """Summary emitted after planning or executing compaction."""

    scanned_count: int
    kept_count: int
    removed_count: int
    expired_count: int
    exact_duplicates_removed: int
    near_duplicates_removed: int
    overflow_removed: int
    bytes_reclaimed_estimate: int
    dry_run: bool
    plan: CompactionPlan


class IndexCompactor:
    """Plans and executes incremental compaction over timeline memory entries."""

    def __init__(self, policy: CompactionPolicy | None = None) -> None:
        self.policy = policy or CompactionPolicy()
        self._tombstones: set[str] = set()

    @property
    def tombstones(self) -> frozenset[str]:
        """Return entry IDs marked deleted during prior compactions."""
        return frozenset(self._tombstones)

    def clear_tombstones(self) -> int:
        """Purge accumulated tombstones and return how many were cleared."""
        count = len(self._tombstones)
        self._tombstones.clear()
        return count

    def plan(
        self,
        entries: Iterable[MemoryEntry],
        now: datetime | None = None,
    ) -> CompactionPlan:
        """Compute which entries should be retained or evicted."""
        policy = self.policy
        anchor = ensure_utc(now or datetime.now(tz=timezone.utc))
        cutoff = (
            anchor - timedelta(days=policy.max_age_days)
            if policy.max_age_days is not None
            else None
        )

        ordered = sorted(
            entries,
            key=lambda e: (e.captured_at, e.entry_id),
            reverse=policy.keep_newest_on_duplicate,
        )

        kept: list[MemoryEntry] = []
        expired: list[str] = []
        exact_dups: list[str] = []
        near_dups: list[str] = []
        seen_hashes: set[str] = set()
        kept_shingles: list[frozenset[str]] = []

        for entry in ordered:
            if entry.entry_id in self._tombstones:
                expired.append(entry.entry_id)
                continue
            if cutoff is not None and entry.captured_at < cutoff:
                expired.append(entry.entry_id)
                continue

            if policy.deduplicate_exact:
                canonical = " ".join(entry.text.lower().split())
                key = f"{entry.app_name.lower()}\x00{canonical}"
                if key in seen_hashes:
                    exact_dups.append(entry.entry_id)
                    continue
                seen_hashes.add(key)

            if policy.near_dup_threshold is not None and entry.text.strip():
                shingles = text_shingles(entry.text, policy.shingle_size)
                is_near_dup = any(
                    jaccard_similarity(shingles, prev) >= policy.near_dup_threshold
                    for prev in kept_shingles
                )
                if is_near_dup:
                    near_dups.append(entry.entry_id)
                    continue
                kept_shingles.append(shingles)

            kept.append(entry)

        overflow: list[str] = []
        if policy.max_entries is not None and len(kept) > policy.max_entries:
            kept.sort(key=lambda e: (e.captured_at, e.entry_id), reverse=True)
            overflow = [e.entry_id for e in kept[policy.max_entries :]]
            kept = kept[: policy.max_entries]

        return CompactionPlan(
            kept_ids=tuple(e.entry_id for e in kept),
            expired_ids=tuple(expired),
            exact_duplicate_ids=tuple(exact_dups),
            near_duplicate_ids=tuple(near_dups),
            overflow_ids=tuple(overflow),
        )

    def compact(
        self,
        store: MemoryStore,
        entries: Sequence[MemoryEntry],
        now: datetime | None = None,
    ) -> CompactionReport:
        """Apply compaction against ``store`` unless ``policy.dry_run`` is True."""
        plan = self.plan(entries, now=now)
        by_id = {e.entry_id: e for e in entries}
        reclaimed = 0
        removed_ids = plan.all_removed_ids

        for entry_id in removed_ids:
            entry = by_id.get(entry_id)
            if entry is not None:
                reclaimed += len(entry.text.encode("utf-8")) + len(entry.window_title.encode("utf-8"))
            if not self.policy.dry_run:
                store.delete(entry_id)
                self._tombstones.add(entry_id)

        return CompactionReport(
            scanned_count=len(entries),
            kept_count=len(plan.kept_ids),
            removed_count=len(removed_ids),
            expired_count=len(plan.expired_ids),
            exact_duplicates_removed=len(plan.exact_duplicate_ids),
            near_duplicates_removed=len(plan.near_duplicate_ids),
            overflow_removed=len(plan.overflow_ids),
            bytes_reclaimed_estimate=reclaimed,
            dry_run=self.policy.dry_run,
            plan=plan,
        )
