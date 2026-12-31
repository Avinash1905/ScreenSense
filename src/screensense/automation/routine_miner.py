"""Frequent sequential pattern miner for discovering automatable routines."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class ActionObservation:
    """Single observed user action along the ScreenSense timeline."""

    timestamp: datetime
    action: str
    app_name: str = ""
    session_id: str = ""

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None:
            object.__setattr__(self, "timestamp", self.timestamp.replace(tzinfo=timezone.utc))
        else:
            object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))

    def signature(self, include_app: bool = True) -> str:
        act = self.action.strip().lower()
        if include_app and self.app_name.strip():
            return f"{self.app_name.strip().lower()}:{act}"
        return act


@dataclass(frozen=True)
class MinedRoutine:
    """Candidate repetitive workflow discovered across action observations."""

    pattern: tuple[str, ...]
    occurrences: int
    session_support: int
    confidence: float
    avg_duration_seconds: float
    estimated_saved_seconds: float

    @property
    def length(self) -> int:
        return len(self.pattern)

    def label(self) -> str:
        return " -> ".join(self.pattern)


@dataclass(frozen=True)
class RoutineMinerConfig:
    """Parameters tuning repetitive sequence extraction."""

    min_length: int = 2
    max_length: int = 5
    min_occurrences: int = 3
    min_session_support: int = 1
    session_gap_seconds: float = 300.0
    include_app_in_signature: bool = True
    collapse_consecutive_repeats: bool = True
    suppress_subpatterns: bool = True

    def __post_init__(self) -> None:
        if self.min_length < 2:
            raise ValueError("min_length must be >= 2")
        if self.max_length < self.min_length:
            raise ValueError("max_length must be >= min_length")
        if self.min_occurrences < 2:
            raise ValueError("min_occurrences must be >= 2")
        if self.session_gap_seconds <= 0:
            raise ValueError("session_gap_seconds must be positive")


def _segment_sessions(
    observations: Iterable[ActionObservation],
    gap_seconds: float,
) -> list[list[ActionObservation]]:
    ordered = sorted(observations, key=lambda o: (o.session_id, o.timestamp))
    if not ordered:
        return []

    sessions: list[list[ActionObservation]] = []
    current: list[ActionObservation] = [ordered[0]]
    max_gap = timedelta(seconds=gap_seconds)

    for item in ordered[1:]:
        prev = current[-1]
        same_session_id = (
            item.session_id == prev.session_id
            if (item.session_id or prev.session_id)
            else True
        )
        within_gap = (item.timestamp - prev.timestamp) <= max_gap
        if same_session_id and within_gap:
            current.append(item)
        else:
            sessions.append(current)
            current = [item]
    sessions.append(current)
    return sessions


def _collapse_runs(
    session: Sequence[ActionObservation],
    include_app: bool,
) -> list[tuple[str, ActionObservation]]:
    collapsed: list[tuple[str, ActionObservation]] = []
    for obs in session:
        sig = obs.signature(include_app=include_app)
        if collapsed and collapsed[-1][0] == sig:
            continue
        collapsed.append((sig, obs))
    return collapsed


def _is_subsequence(short: tuple[str, ...], long: tuple[str, ...]) -> bool:
    if len(short) >= len(long):
        return False
    width = len(short)
    return any(long[idx : idx + width] == short for idx in range(len(long) - width + 1))


class RoutineMiner:
    """Discovers frequent contiguous action n-grams as automation candidates."""

    def __init__(self, config: RoutineMinerConfig | None = None) -> None:
        self.config = config or RoutineMinerConfig()

    def mine(
        self,
        observations: Iterable[ActionObservation],
        top_k: int = 20,
    ) -> list[MinedRoutine]:
        """Extract and rank recurring action sequences from observations."""
        cfg = self.config
        sessions = _segment_sessions(observations, cfg.session_gap_seconds)
        if not sessions:
            return []

        counts: dict[tuple[str, ...], int] = defaultdict(int)
        prefix_counts: dict[tuple[str, ...], int] = defaultdict(int)
        session_hits: dict[tuple[str, ...], set[int]] = defaultdict(set)
        durations: dict[tuple[str, ...], list[float]] = defaultdict(list)

        for sess_idx, raw_session in enumerate(sessions):
            items = (
                _collapse_runs(raw_session, cfg.include_app_in_signature)
                if cfg.collapse_consecutive_repeats
                else [(o.signature(cfg.include_app_in_signature), o) for o in raw_session]
            )
            n = len(items)
            for length in range(1, min(cfg.max_length, n) + 1):
                for start in range(n - length + 1):
                    window = items[start : start + length]
                    pattern = tuple(sig for sig, _ in window)
                    if length == 1:
                        prefix_counts[pattern] += 1
                        continue
                    prefix_counts[pattern] += 1
                    if length < cfg.min_length:
                        continue
                    counts[pattern] += 1
                    session_hits[pattern].add(sess_idx)
                    span = (window[-1][1].timestamp - window[0][1].timestamp).total_seconds()
                    durations[pattern].append(max(0.0, span))

        candidates: list[MinedRoutine] = []
        for pattern, occ in counts.items():
            support = len(session_hits[pattern])
            if occ < cfg.min_occurrences or support < cfg.min_session_support:
                continue
            prefix = pattern[:-1]
            denom = prefix_counts.get(prefix, occ)
            confidence = min(1.0, occ / denom) if denom else 0.0
            dur_list = durations[pattern]
            avg_dur = sum(dur_list) / len(dur_list) if dur_list else 0.0
            est_saved = avg_dur * max(0, occ - 1)
            candidates.append(
                MinedRoutine(
                    pattern=pattern,
                    occurrences=occ,
                    session_support=support,
                    confidence=round(confidence, 4),
                    avg_duration_seconds=round(avg_dur, 2),
                    estimated_saved_seconds=round(est_saved, 2),
                )
            )

        candidates.sort(
            key=lambda r: (r.occurrences * r.length, r.confidence, r.estimated_saved_seconds),
            reverse=True,
        )

        if cfg.suppress_subpatterns:
            filtered: list[MinedRoutine] = []
            for cand in candidates:
                dominated = any(
                    _is_subsequence(cand.pattern, kept.pattern)
                    and kept.occurrences >= cand.occurrences * 0.8
                    for kept in filtered
                )
                if not dominated:
                    filtered.append(cand)
            candidates = filtered

        return candidates[:top_k]
