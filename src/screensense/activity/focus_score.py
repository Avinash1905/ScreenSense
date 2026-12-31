"""Deep-work focus score calculation and uninterrupted block detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

DEFAULT_FOCUS_CATEGORIES = frozenset({"coding", "terminal", "design", "documentation", "planning"})
DEFAULT_DISTRACTION_CATEGORIES = frozenset({"social", "media", "browsing"})


@dataclass(frozen=True)
class FocusSlice:
    """Single activity interval feeding the focus score calculator."""

    start: datetime
    duration_seconds: float
    category: str
    is_idle: bool = False


@dataclass(frozen=True)
class DeepWorkBlock:
    """Sustained uninterrupted stretch of focused work."""

    start: datetime
    end: datetime
    duration_seconds: float
    dominant_category: str
    slice_count: int


@dataclass(frozen=True)
class FocusWeights:
    """Weights and thresholds controlling the 0–100 focus score formula."""

    productive_weight: float = 0.40
    continuity_weight: float = 0.25
    deep_block_weight: float = 0.20
    distraction_penalty_weight: float = 0.15
    deep_block_min_seconds: float = 1500.0  # 25 min Pomodoro threshold
    target_deep_ratio: float = 0.55
    switch_ceiling_per_hour: float = 40.0
    max_bridge_gap_seconds: float = 90.0


@dataclass(frozen=True)
class FocusScoreReport:
    """Calculated focus score, letter grade, breakdown, and deep-work blocks."""

    score: float
    grade: str
    productive_ratio: float
    distraction_ratio: float
    deep_work_seconds: float
    deep_work_ratio: float
    switches_per_hour: float
    component_scores: dict[str, float]
    deep_blocks: tuple[DeepWorkBlock, ...]
    recommendations: tuple[str, ...]


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _grade_for_score(score: float) -> str:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 55.0:
        return "D"
    return "F"


def find_deep_work_blocks(
    slices: Sequence[FocusSlice],
    focus_categories: frozenset[str] = DEFAULT_FOCUS_CATEGORIES,
    min_seconds: float = 1500.0,
    max_bridge_gap_seconds: float = 90.0,
) -> list[DeepWorkBlock]:
    """Identify sustained stretches of focus categories meeting `min_seconds`."""
    from datetime import timedelta

    active = sorted((s for s in slices if not s.is_idle and s.duration_seconds > 0), key=lambda s: s.start)
    if not active:
        return []

    blocks: list[DeepWorkBlock] = []
    block_start: datetime | None = None
    block_end: datetime | None = None
    cat_totals: dict[str, float] = {}
    count = 0

    def _flush() -> None:
        if block_start is None or block_end is None:
            return
        dur = sum(cat_totals.values())
        if dur >= min_seconds:
            dominant = max(cat_totals, key=cat_totals.__getitem__)
            blocks.append(DeepWorkBlock(block_start, block_end, round(dur, 2), dominant, count))

    for sl in active:
        sl_end = sl.start + timedelta(seconds=sl.duration_seconds)
        if sl.category not in focus_categories:
            _flush()
            block_start = None
            block_end = None
            cat_totals = {}
            count = 0
            continue
        if block_start is None or block_end is None:
            block_start = sl.start
            block_end = sl_end
            cat_totals = {sl.category: sl.duration_seconds}
            count = 1
        elif (sl.start - block_end).total_seconds() <= max_bridge_gap_seconds:
            block_end = max(block_end, sl_end)
            cat_totals[sl.category] = cat_totals.get(sl.category, 0.0) + sl.duration_seconds
            count += 1
        else:
            _flush()
            block_start = sl.start
            block_end = sl_end
            cat_totals = {sl.category: sl.duration_seconds}
            count = 1

    _flush()
    return blocks


def compute_focus_score(
    slices: Sequence[FocusSlice],
    switch_count: int = 0,
    weights: FocusWeights | None = None,
    focus_categories: frozenset[str] = DEFAULT_FOCUS_CATEGORIES,
    distraction_categories: frozenset[str] = DEFAULT_DISTRACTION_CATEGORIES,
) -> FocusScoreReport:
    """Compute a 0–100 deep-work focus score from ordered activity slices."""
    cfg = weights or FocusWeights()
    active = [s for s in slices if not s.is_idle and s.duration_seconds > 0]
    total_sec = sum(s.duration_seconds for s in active)
    if total_sec <= 0.0:
        return FocusScoreReport(0.0, "F", 0.0, 0.0, 0.0, 0.0, 0.0, {}, (), ("No active time recorded.",))

    prod_sec = sum(s.duration_seconds for s in active if s.category in focus_categories)
    dist_sec = sum(s.duration_seconds for s in active if s.category in distraction_categories)
    prod_ratio = prod_sec / total_sec
    dist_ratio = dist_sec / total_sec

    hours = total_sec / 3600.0
    sw_per_hour = max(0, switch_count) / hours if hours > 0 else 0.0
    continuity = _clamp01(1.0 - sw_per_hour / cfg.switch_ceiling_per_hour)

    blocks = tuple(
        find_deep_work_blocks(
            active,
            focus_categories=focus_categories,
            min_seconds=cfg.deep_block_min_seconds,
            max_bridge_gap_seconds=cfg.max_bridge_gap_seconds,
        )
    )
    deep_sec = sum(b.duration_seconds for b in blocks)
    deep_ratio = deep_sec / total_sec
    deep_component = _clamp01(deep_ratio / cfg.target_deep_ratio)
    clean_component = _clamp01(1.0 - dist_ratio * 1.5)

    weighted = (
        cfg.productive_weight * prod_ratio
        + cfg.continuity_weight * continuity
        + cfg.deep_block_weight * deep_component
        + cfg.distraction_penalty_weight * clean_component
    )
    weight_sum = (
        cfg.productive_weight
        + cfg.continuity_weight
        + cfg.deep_block_weight
        + cfg.distraction_penalty_weight
    )
    score = round(_clamp01(weighted / weight_sum) * 100.0, 2) if weight_sum > 0 else 0.0

    recs: list[str] = []
    if sw_per_hour > 25:
        recs.append("Batch communication checks to lower hourly context switching.")
    if deep_ratio < 0.30:
        recs.append("Protect at least two uninterrupted 25+ minute deep-work blocks.")
    if dist_ratio > 0.20:
        recs.append("Limit high-distraction browsing/social sites during core hours.")
    if not recs:
        recs.append("Strong sustained focus maintained across the session.")

    return FocusScoreReport(
        score=score,
        grade=_grade_for_score(score),
        productive_ratio=round(prod_ratio, 4),
        distraction_ratio=round(dist_ratio, 4),
        deep_work_seconds=round(deep_sec, 2),
        deep_work_ratio=round(deep_ratio, 4),
        switches_per_hour=round(sw_per_hour, 2),
        component_scores={
            "productive": round(prod_ratio * 100.0, 1),
            "continuity": round(continuity * 100.0, 1),
            "deep_blocks": round(deep_component * 100.0, 1),
            "low_distraction": round(clean_component * 100.0, 1),
        },
        deep_blocks=blocks,
        recommendations=tuple(recs),
    )
