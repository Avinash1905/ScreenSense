"""Retention TTL enforcement and automatic purge planning for captured frames."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from screensense.capture.storage import FrameLedgerEntry, FrameMetadataLedger


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    """Bounds enforced when pruning stored frame metadata and blobs."""

    ttl_seconds: int = 3600
    max_total_bytes: int = 1024 * 1024 * 1024
    max_frame_count: int = 10000
    preserve_pinned: bool = True

    def __post_init__(self) -> None:
        if self.ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        if self.max_total_bytes <= 0:
            raise ValueError("max_total_bytes must be positive")
        if self.max_frame_count <= 0:
            raise ValueError("max_frame_count must be positive")


@dataclass(frozen=True, slots=True)
class PurgeCandidate:
    """Single frame selected for deletion along with the triggering reason."""

    frame_id: str
    reason: str
    compressed_bytes: int


@dataclass(frozen=True, slots=True)
class PurgeReport:
    """Summary of a retention evaluation or execution pass."""

    dry_run: bool
    evaluated_count: int
    purged_ids: tuple[str, ...]
    bytes_reclaimed: int
    skipped_pinned: int
    reasons: dict[str, int]


class RetentionPolicyEngine:
    """Evaluates FrameMetadataLedger entries against TTL, count, and byte limits."""

    def __init__(self, policy: RetentionPolicy | None = None) -> None:
        self.policy = policy or RetentionPolicy()

    def plan(self, ledger: FrameMetadataLedger, *, now_ms: int) -> list[PurgeCandidate]:
        """Compute an ordered list of frames eligible for purging without mutating state."""
        entries = ledger.active_entries()
        cutoff_ms = now_ms - self.policy.ttl_seconds * 1000
        selected: dict[str, PurgeCandidate] = {}

        # Pass 1: TTL expiration.
        for entry in entries:
            if entry.pinned and self.policy.preserve_pinned:
                continue
            if entry.timestamp_ms < cutoff_ms:
                selected[entry.frame_id] = PurgeCandidate(
                    frame_id=entry.frame_id,
                    reason="ttl_expired",
                    compressed_bytes=entry.compressed_bytes,
                )

        remaining: list[FrameLedgerEntry] = [e for e in entries if e.frame_id not in selected]
        total_bytes = sum(e.compressed_bytes for e in remaining)
        total_count = len(remaining)

        # Pass 2: Enforce count and byte ceilings oldest-first.
        for entry in remaining:
            over_count = total_count > self.policy.max_frame_count
            over_bytes = total_bytes > self.policy.max_total_bytes
            if not over_count and not over_bytes:
                break
            if entry.pinned and self.policy.preserve_pinned:
                continue
            reason = "max_frame_count" if over_count else "max_total_bytes"
            selected[entry.frame_id] = PurgeCandidate(
                frame_id=entry.frame_id,
                reason=reason,
                compressed_bytes=entry.compressed_bytes,
            )
            total_count -= 1
            total_bytes -= entry.compressed_bytes

        return list(selected.values())

    def enforce(
        self,
        ledger: FrameMetadataLedger,
        *,
        now_ms: int,
        dry_run: bool = False,
        on_delete: Callable[[FrameLedgerEntry], None] | None = None,
    ) -> PurgeReport:
        """Apply retention rules to the ledger and return a detailed PurgeReport."""
        active = ledger.active_entries()
        skipped_pinned = sum(1 for e in active if e.pinned) if self.policy.preserve_pinned else 0
        candidates = self.plan(ledger, now_ms=now_ms)
        purged_ids: list[str] = []
        reclaimed = 0
        reason_counts: dict[str, int] = {}

        for candidate in candidates:
            entry = ledger.get(candidate.frame_id)
            if entry is None:
                continue
            if not dry_run:
                if on_delete is not None:
                    on_delete(entry)
                ledger.mark_deleted(candidate.frame_id)
            purged_ids.append(candidate.frame_id)
            reclaimed += candidate.compressed_bytes
            reason_counts[candidate.reason] = reason_counts.get(candidate.reason, 0) + 1

        return PurgeReport(
            dry_run=dry_run,
            evaluated_count=len(active),
            purged_ids=tuple(purged_ids),
            bytes_reclaimed=reclaimed,
            skipped_pinned=skipped_pinned,
            reasons=reason_counts,
        )
