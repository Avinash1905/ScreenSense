"""Context-switch frequency, thrashing bursts, and transition matrix analysis."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence


@dataclass(frozen=True)
class SwitchEvent:
    """Ordered active-application observation used for switch analysis."""

    timestamp: datetime
    app_name: str
    category: str = "other"
    duration_seconds: float = 0.0


@dataclass(frozen=True)
class SwitchTransition:
    """Single observed transition from one application to another."""

    timestamp: datetime
    from_app: str
    to_app: str
    from_category: str
    to_category: str
    is_cross_category: bool
    is_rapid: bool


@dataclass(frozen=True)
class ThrashBurst:
    """Window of elevated back-and-forth switching between apps."""

    start: datetime
    end: datetime
    switch_count: int
    apps_involved: tuple[str, ...]


@dataclass(frozen=True)
class SwitchReport:
    """Comprehensive context-switching summary for a period."""

    total_switches: int
    cross_category_switches: int
    rapid_switches: int
    switches_per_hour: float
    mean_dwell_seconds: float
    fragmentation_index: float
    top_pairs: tuple[tuple[str, str, int], ...]
    hourly_counts: dict[int, int]
    thrash_bursts: tuple[ThrashBurst, ...]


def extract_transitions(
    events: Sequence[SwitchEvent],
    rapid_threshold_seconds: float = 30.0,
) -> list[SwitchTransition]:
    """Extract ordered app-change transitions from an event sequence."""
    if len(events) < 2:
        return []
    ordered = sorted(events, key=lambda e: e.timestamp)
    transitions: list[SwitchTransition] = []

    for idx in range(1, len(ordered)):
        prev = ordered[idx - 1]
        curr = ordered[idx]
        if prev.app_name.strip().lower() == curr.app_name.strip().lower():
            continue
        dwell = prev.duration_seconds or max(0.0, (curr.timestamp - prev.timestamp).total_seconds())
        transitions.append(
            SwitchTransition(
                timestamp=curr.timestamp,
                from_app=prev.app_name,
                to_app=curr.app_name,
                from_category=prev.category,
                to_category=curr.category,
                is_cross_category=prev.category != curr.category,
                is_rapid=dwell < rapid_threshold_seconds,
            )
        )
    return transitions


def detect_thrash_bursts(
    transitions: Sequence[SwitchTransition],
    window_seconds: float = 300.0,
    min_switches: int = 6,
) -> list[ThrashBurst]:
    """Detect sliding-window bursts of excessive context switching."""
    if len(transitions) < min_switches:
        return []
    bursts: list[ThrashBurst] = []
    left = 0
    for right in range(len(transitions)):
        while (transitions[right].timestamp - transitions[left].timestamp).total_seconds() > window_seconds:
            left += 1
        count = right - left + 1
        if count >= min_switches:
            apps = sorted({t.from_app for t in transitions[left : right + 1]} | {t.to_app for t in transitions[left : right + 1]})
            burst = ThrashBurst(
                start=transitions[left].timestamp,
                end=transitions[right].timestamp,
                switch_count=count,
                apps_involved=tuple(apps),
            )
            if bursts and burst.start <= bursts[-1].end:
                merged_apps = tuple(sorted(set(bursts[-1].apps_involved) | set(apps)))
                bursts[-1] = ThrashBurst(
                    start=bursts[-1].start,
                    end=max(bursts[-1].end, burst.end),
                    switch_count=max(bursts[-1].switch_count, count),
                    apps_involved=merged_apps,
                )
            else:
                bursts.append(burst)
    return bursts


def build_transition_matrix(transitions: Sequence[SwitchTransition]) -> dict[str, dict[str, int]]:
    """Build adjacency matrix mapping `from_app -> {to_app: count}`."""
    matrix: dict[str, dict[str, int]] = defaultdict(dict)
    for trans in transitions:
        row = matrix[trans.from_app]
        row[trans.to_app] = row.get(trans.to_app, 0) + 1
    return dict(matrix)


def analyze_context_switches(
    events: Sequence[SwitchEvent],
    rapid_threshold_seconds: float = 30.0,
    burst_window_seconds: float = 300.0,
    burst_min_switches: int = 6,
) -> SwitchReport:
    """Compute switch rates, dwell metrics, top pairs, and thrash bursts."""
    if not events:
        return SwitchReport(0, 0, 0, 0.0, 0.0, 0.0, (), {}, ())

    ordered = sorted(events, key=lambda e: e.timestamp)
    transitions = extract_transitions(ordered, rapid_threshold_seconds=rapid_threshold_seconds)
    total_duration = sum(max(0.0, e.duration_seconds) for e in ordered)
    if total_duration <= 0.0 and len(ordered) >= 2:
        total_duration = max(0.0, (ordered[-1].timestamp - ordered[0].timestamp).total_seconds())

    hours = total_duration / 3600.0 if total_duration > 0 else 0.0
    total_sw = len(transitions)
    cross_sw = sum(1 for t in transitions if t.is_cross_category)
    rapid_sw = sum(1 for t in transitions if t.is_rapid)
    sw_per_hour = total_sw / hours if hours > 0 else 0.0
    mean_dwell = total_duration / (total_sw + 1) if total_duration > 0 else 0.0

    # Normalized fragmentation in [0, 1]: 0 = uninterrupted, 1 = constant switching (~60+/hr)
    rate_norm = min(1.0, sw_per_hour / 60.0)
    rapid_ratio = rapid_sw / total_sw if total_sw else 0.0
    fragmentation = round(min(1.0, 0.65 * rate_norm + 0.35 * rapid_ratio), 4)

    pair_counts: Counter[tuple[str, str]] = Counter()
    hourly: dict[int, int] = defaultdict(int)
    for trans in transitions:
        pair = tuple(sorted((trans.from_app, trans.to_app)))
        pair_counts[(pair[0], pair[1])] += 1
        hourly[trans.timestamp.hour] += 1

    top_pairs = tuple((a, b, cnt) for (a, b), cnt in pair_counts.most_common(5))
    bursts = tuple(
        detect_thrash_bursts(
            transitions,
            window_seconds=burst_window_seconds,
            min_switches=burst_min_switches,
        )
    )

    return SwitchReport(
        total_switches=total_sw,
        cross_category_switches=cross_sw,
        rapid_switches=rapid_sw,
        switches_per_hour=round(sw_per_hour, 2),
        mean_dwell_seconds=round(mean_dwell, 2),
        fragmentation_index=fragmentation,
        top_pairs=top_pairs,
        hourly_counts=dict(sorted(hourly.items())),
        thrash_bursts=bursts,
    )
