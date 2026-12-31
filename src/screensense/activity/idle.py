"""Idle, micro-idle, and away-from-keyboard detector with meeting grace."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Sequence


class IdleState(str, Enum):
    """Classified user presence state."""

    ACTIVE = "active"
    MICRO_IDLE = "micro_idle"
    IDLE = "idle"
    AWAY = "away"


@dataclass(frozen=True)
class PresenceSample:
    """Point-in-time user input and screen activity observation."""

    timestamp: datetime
    seconds_since_input: float
    screen_changed: bool = False
    in_meeting: bool = False
    is_locked: bool = False


@dataclass(frozen=True)
class IdleConfig:
    """Threshold configuration for idle and away classification."""

    micro_idle_seconds: float = 60.0
    idle_seconds: float = 300.0
    away_seconds: float = 900.0
    meeting_idle_multiplier: float = 3.0
    screen_change_grace_seconds: float = 120.0


@dataclass(frozen=True)
class IdleSegment:
    """Merged contiguous interval spent in an idle or away state."""

    state: IdleState
    start: datetime
    end: datetime
    duration_seconds: float
    reason: str


@dataclass(frozen=True)
class IdleSummary:
    """Aggregated presence breakdown across an observed timeline."""

    active_seconds: float
    micro_idle_seconds: float
    idle_seconds: float
    away_seconds: float
    active_ratio: float
    longest_away_seconds: float
    segments: tuple[IdleSegment, ...]


def classify_presence(sample: PresenceSample, config: IdleConfig | None = None) -> tuple[IdleState, str]:
    """Classify a single `PresenceSample` into a presence state and reason."""
    cfg = config or IdleConfig()
    if sample.is_locked:
        if sample.seconds_since_input >= cfg.away_seconds:
            return (IdleState.AWAY, "screen_locked_extended")
        return (IdleState.IDLE, "screen_locked")

    multiplier = cfg.meeting_idle_multiplier if sample.in_meeting else 1.0
    idle_limit = cfg.idle_seconds * multiplier
    away_limit = cfg.away_seconds * multiplier
    elapsed = max(0.0, sample.seconds_since_input)

    if sample.screen_changed and elapsed < idle_limit + cfg.screen_change_grace_seconds:
        return (IdleState.ACTIVE, "screen_activity_detected")
    if elapsed >= away_limit:
        return (IdleState.AWAY, "no_input_extended")
    if elapsed >= idle_limit:
        return (IdleState.IDLE, "no_input_idle")
    if elapsed >= cfg.micro_idle_seconds and not sample.in_meeting:
        return (IdleState.MICRO_IDLE, "brief_pause")
    return (IdleState.ACTIVE, "recent_input")


def detect_idle_segments(
    samples: Sequence[PresenceSample],
    config: IdleConfig | None = None,
) -> list[IdleSegment]:
    """Merge consecutive non-active samples into contiguous `IdleSegment` intervals."""
    if len(samples) < 2:
        return []
    ordered = sorted(samples, key=lambda s: s.timestamp)
    segments: list[IdleSegment] = []

    current_state: IdleState | None = None
    current_reason = ""
    seg_start: datetime | None = None
    seg_end: datetime | None = None

    def _flush() -> None:
        if current_state is not None and seg_start is not None and seg_end is not None:
            dur = max(0.0, (seg_end - seg_start).total_seconds())
            if dur > 0.0:
                segments.append(
                    IdleSegment(
                        state=current_state,
                        start=seg_start,
                        end=seg_end,
                        duration_seconds=round(dur, 3),
                        reason=current_reason,
                    )
                )

    for idx in range(len(ordered) - 1):
        curr = ordered[idx]
        nxt = ordered[idx + 1]
        state, reason = classify_presence(curr, config)
        if state == IdleState.ACTIVE:
            _flush()
            current_state = None
            seg_start = None
            seg_end = None
            continue
        if state == current_state:
            seg_end = nxt.timestamp
        else:
            _flush()
            current_state = state
            current_reason = reason
            seg_start = curr.timestamp
            seg_end = nxt.timestamp

    _flush()
    return segments


def summarize_presence(
    samples: Sequence[PresenceSample],
    config: IdleConfig | None = None,
) -> IdleSummary:
    """Compute active, micro-idle, idle, and away totals over a timeline."""
    if len(samples) < 2:
        return IdleSummary(0.0, 0.0, 0.0, 0.0, 1.0, 0.0, ())

    ordered = sorted(samples, key=lambda s: s.timestamp)
    totals = {
        IdleState.ACTIVE: 0.0,
        IdleState.MICRO_IDLE: 0.0,
        IdleState.IDLE: 0.0,
        IdleState.AWAY: 0.0,
    }
    for idx in range(len(ordered) - 1):
        delta = max(0.0, (ordered[idx + 1].timestamp - ordered[idx].timestamp).total_seconds())
        state, _ = classify_presence(ordered[idx], config)
        totals[state] += delta

    segments = tuple(detect_idle_segments(ordered, config))
    away_durs = [seg.duration_seconds for seg in segments if seg.state == IdleState.AWAY]
    grand_total = sum(totals.values())
    active_ratio = totals[IdleState.ACTIVE] / grand_total if grand_total > 0 else 1.0

    return IdleSummary(
        active_seconds=round(totals[IdleState.ACTIVE], 3),
        micro_idle_seconds=round(totals[IdleState.MICRO_IDLE], 3),
        idle_seconds=round(totals[IdleState.IDLE], 3),
        away_seconds=round(totals[IdleState.AWAY], 3),
        active_ratio=round(active_ratio, 4),
        longest_away_seconds=round(max(away_durs) if away_durs else 0.0, 3),
        segments=segments,
    )
