"""Meeting-vs-solo maker time split and schedule fragmentation analyzer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

MEETING_APPS = frozenset({"zoom", "microsoft teams", "teams", "webex", "whereby", "skype", "slack huddle"})
MEETING_TITLE_TOKENS = ("meet.google.com", "zoom meeting", "standup", "sync", "retro", "1:1", "interview", "call with")


@dataclass(frozen=True)
class TimeBlock:
    """Activity interval evaluated as meeting or solo work."""

    start: datetime
    duration_seconds: float
    app_name: str
    window_title: str = ""
    category: str = "other"
    is_idle: bool = False


@dataclass(frozen=True)
class MeetingSpan:
    """Merged contiguous meeting block."""

    start: datetime
    end: datetime
    duration_seconds: float
    label: str


@dataclass(frozen=True)
class MeetingSplitReport:
    """Summary comparing meeting time against uninterrupted solo maker time."""

    meeting_seconds: float
    solo_seconds: float
    meeting_ratio: float
    solo_ratio: float
    meeting_count: int
    avg_meeting_seconds: float
    longest_meeting_seconds: float
    longest_solo_gap_seconds: float
    load_level: str
    meetings: tuple[MeetingSpan, ...]
    recommendations: tuple[str, ...]


def is_meeting_block(block: TimeBlock) -> bool:
    """Return True if a `TimeBlock` represents a synchronous meeting or call."""
    if block.is_idle:
        return False
    if block.category.lower() == "meeting":
        return True
    app_lower = block.app_name.lower()
    if any(name in app_lower for name in MEETING_APPS):
        return True
    title_lower = block.window_title.lower()
    return any(token in title_lower for token in MEETING_TITLE_TOKENS)


def _merge_meetings(blocks: Sequence[TimeBlock], max_gap_seconds: float = 120.0) -> list[MeetingSpan]:
    meeting_blocks = sorted((b for b in blocks if is_meeting_block(b) and b.duration_seconds > 0), key=lambda b: b.start)
    if not meeting_blocks:
        return []

    merged: list[MeetingSpan] = []
    cur_start = meeting_blocks[0].start
    cur_end = cur_start + timedelta(seconds=meeting_blocks[0].duration_seconds)
    cur_label = meeting_blocks[0].window_title.strip() or meeting_blocks[0].app_name

    for blk in meeting_blocks[1:]:
        blk_end = blk.start + timedelta(seconds=blk.duration_seconds)
        if (blk.start - cur_end).total_seconds() <= max_gap_seconds:
            cur_end = max(cur_end, blk_end)
        else:
            dur = (cur_end - cur_start).total_seconds()
            merged.append(MeetingSpan(cur_start, cur_end, round(dur, 2), cur_label))
            cur_start = blk.start
            cur_end = blk_end
            cur_label = blk.window_title.strip() or blk.app_name

    merged.append(MeetingSpan(cur_start, cur_end, round((cur_end - cur_start).total_seconds(), 2), cur_label))
    return merged


def _longest_solo_streak(blocks: Sequence[TimeBlock]) -> float:
    solo_blocks = sorted((b for b in blocks if not b.is_idle and b.duration_seconds > 0), key=lambda b: b.start)
    best = 0.0
    current = 0.0
    prev_end: datetime | None = None

    for blk in solo_blocks:
        if is_meeting_block(blk):
            best = max(best, current)
            current = 0.0
            prev_end = None
            continue
        blk_end = blk.start + timedelta(seconds=blk.duration_seconds)
        if prev_end is not None and (blk.start - prev_end).total_seconds() <= 300.0:
            current += blk.duration_seconds
        else:
            best = max(best, current)
            current = blk.duration_seconds
        prev_end = blk_end if prev_end is None else max(prev_end, blk_end)
    return max(best, current)


def _classify_load(meeting_ratio: float) -> str:
    if meeting_ratio >= 0.60:
        return "overloaded"
    if meeting_ratio >= 0.40:
        return "heavy"
    if meeting_ratio >= 0.20:
        return "balanced"
    return "light"


def analyze_meeting_split(
    blocks: Sequence[TimeBlock],
    merge_gap_seconds: float = 120.0,
) -> MeetingSplitReport:
    """Compute meeting-vs-solo duration breakdown and schedule health insights."""
    active = [b for b in blocks if not b.is_idle and b.duration_seconds > 0]
    if not active:
        return MeetingSplitReport(0.0, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0, "light", (), ("No active time recorded.",))

    meetings = tuple(_merge_meetings(active, max_gap_seconds=merge_gap_seconds))
    meeting_sec = sum(b.duration_seconds for b in active if is_meeting_block(b))
    total_sec = sum(b.duration_seconds for b in active)
    solo_sec = max(0.0, total_sec - meeting_sec)

    meeting_ratio = meeting_sec / total_sec
    solo_ratio = solo_sec / total_sec
    count = len(meetings)
    avg_meeting = (sum(m.duration_seconds for m in meetings) / count) if count else 0.0
    longest_meeting = max((m.duration_seconds for m in meetings), default=0.0)
    longest_solo = _longest_solo_streak(active)
    load_level = _classify_load(meeting_ratio)

    recs: list[str] = []
    if load_level in ("heavy", "overloaded"):
        recs.append("Consider consolidating meetings to protect multi-hour maker blocks.")
    if longest_solo < 3600.0 and count >= 2:
        recs.append("Longest solo window is under 60 minutes; add buffer blocks between calls.")
    if avg_meeting > 2700.0:
        recs.append("Average meeting exceeds 45 minutes; shorten default durations.")
    if not recs:
        recs.append("Healthy balance between synchronous meetings and solo maker time.")

    return MeetingSplitReport(
        meeting_seconds=round(meeting_sec, 2),
        solo_seconds=round(solo_sec, 2),
        meeting_ratio=round(meeting_ratio, 4),
        solo_ratio=round(solo_ratio, 4),
        meeting_count=count,
        avg_meeting_seconds=round(avg_meeting, 2),
        longest_meeting_seconds=round(longest_meeting, 2),
        longest_solo_gap_seconds=round(longest_solo, 2),
        load_level=load_level,
        meetings=meetings,
        recommendations=tuple(recs),
    )
