"""Unified activity scorecard aggregator combining focus, balance, and wellbeing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class ScorecardInput:
    """Normalized metrics fed into the composite activity scorecard."""

    period_label: str
    active_hours: float
    focus_score: float
    meeting_ratio: float
    burnout_risk_score: float
    goal_completion_rate: float
    switches_per_hour: float = 0.0
    anomaly_count: int = 0
    top_project: str = "unassigned"
    highlights: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScorecardWeights:
    """Component weights summing dynamically to compute the composite score."""

    focus: float = 0.35
    balance: float = 0.20
    wellbeing: float = 0.20
    goals: float = 0.15
    stability: float = 0.10


@dataclass(frozen=True)
class ActivityScorecard:
    """Composite scorecard with sub-scores, letter grade, delta, and takeaways."""

    period_label: str
    composite_score: float
    grade: str
    active_hours: float
    sub_scores: dict[str, float]
    delta_from_previous: float | None
    top_project: str
    strengths: tuple[str, ...]
    action_items: tuple[str, ...]
    metadata: dict[str, str | int | float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "period_label": self.period_label,
            "composite_score": self.composite_score,
            "grade": self.grade,
            "active_hours": self.active_hours,
            "sub_scores": dict(self.sub_scores),
            "delta_from_previous": self.delta_from_previous,
            "top_project": self.top_project,
            "strengths": list(self.strengths),
            "action_items": list(self.action_items),
            "metadata": dict(self.metadata),
        }


def _clamp100(value: float) -> float:
    return max(0.0, min(100.0, value))


def _grade(score: float) -> str:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 55.0:
        return "D"
    return "F"


def _balance_score(meeting_ratio: float) -> float:
    """Peak score around 10–30% meetings; penalize heavy meeting overload."""
    ratio = max(0.0, min(1.0, meeting_ratio))
    if 0.10 <= ratio <= 0.30:
        return 100.0
    if ratio < 0.10:
        return 85.0 + ratio * 150.0
    penalty = (ratio - 0.30) * 145.0
    return _clamp100(100.0 - penalty)


def _stability_score(switches_per_hour: float, anomaly_count: int) -> float:
    sw_penalty = min(65.0, max(0.0, switches_per_hour - 10.0) * 1.4)
    anom_penalty = min(35.0, max(0, anomaly_count) * 8.0)
    return _clamp100(100.0 - sw_penalty - anom_penalty)


def build_scorecard(
    data: ScorecardInput,
    weights: ScorecardWeights | None = None,
    previous: ActivityScorecard | None = None,
) -> ActivityScorecard:
    """Aggregate activity domain metrics into a unified `ActivityScorecard`."""
    w = weights or ScorecardWeights()
    sub_scores = {
        "focus": round(_clamp100(data.focus_score), 1),
        "balance": round(_balance_score(data.meeting_ratio), 1),
        "wellbeing": round(_clamp100(100.0 - data.burnout_risk_score), 1),
        "goals": round(_clamp100(data.goal_completion_rate * 100.0), 1),
        "stability": round(_stability_score(data.switches_per_hour, data.anomaly_count), 1),
    }

    total_w = w.focus + w.balance + w.wellbeing + w.goals + w.stability
    if total_w <= 0.0:
        composite = 0.0
    else:
        weighted = (
            w.focus * sub_scores["focus"]
            + w.balance * sub_scores["balance"]
            + w.wellbeing * sub_scores["wellbeing"]
            + w.goals * sub_scores["goals"]
            + w.stability * sub_scores["stability"]
        )
        composite = round(_clamp100(weighted / total_w), 2)

    delta = round(composite - previous.composite_score, 2) if previous is not None else None

    strengths = [name for name, val in sub_scores.items() if val >= 80.0]
    if data.highlights:
        strengths.extend(data.highlights[:2])

    actions: list[str] = []
    if sub_scores["focus"] < 70.0:
        actions.append("Schedule protected deep-work blocks with notifications muted.")
    if sub_scores["balance"] < 70.0:
        actions.append("Reduce meeting ratio below 35% to regain solo maker capacity.")
    if sub_scores["wellbeing"] < 65.0:
        actions.append("Shorten late-hours streaks and enforce regular break resets.")
    if sub_scores["goals"] < 70.0:
        actions.append("Recalibrate daily targets or focus on sustaining core streaks.")
    if sub_scores["stability"] < 65.0:
        actions.append("Investigate distraction spikes and batch app-switching windows.")
    if not actions:
        actions.append("Maintain current cadence and review weekly trends.")

    return ActivityScorecard(
        period_label=data.period_label,
        composite_score=composite,
        grade=_grade(composite),
        active_hours=round(max(0.0, data.active_hours), 2),
        sub_scores=sub_scores,
        delta_from_previous=delta,
        top_project=data.top_project or "unassigned",
        strengths=tuple(strengths),
        action_items=tuple(actions),
        metadata={
            "meeting_ratio": round(data.meeting_ratio, 4),
            "switches_per_hour": round(data.switches_per_hour, 2),
            "anomaly_count": data.anomaly_count,
        },
    )


def format_scorecard_markdown(card: ActivityScorecard) -> str:
    """Format an `ActivityScorecard` as a concise markdown status card."""
    delta_txt = ""
    if card.delta_from_previous is not None:
        sign = "+" if card.delta_from_previous >= 0 else ""
        delta_txt = f" ({sign}{card.delta_from_previous:.1f} vs prior)"
    lines = [
        f"## Activity Scorecard — {card.period_label}",
        f"- **Composite Score:** {card.composite_score:.1f}/100 ({card.grade}){delta_txt}",
        f"- **Active Time:** {card.active_hours:.2f}h",
        f"- **Top Project:** {card.top_project}",
        "",
        "### Dimensions",
    ]
    for dim, val in card.sub_scores.items():
        lines.append(f"- {dim.capitalize()}: {val:.1f}/100")
    if card.action_items:
        lines.append("")
        lines.append("### Action Items")
        for item in card.action_items:
            lines.append(f"- {item}")
    return "\n".join(lines)


def rank_scorecards(cards: Mapping[str, ActivityScorecard]) -> list[tuple[str, float]]:
    """Return `(label, composite_score)` pairs sorted from highest to lowest."""
    return sorted(((label, card.composite_score) for label, card in cards.items()), key=lambda kv: kv[1], reverse=True)
