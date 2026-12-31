"""Statistical distraction spike and context-switch anomaly detector."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from statistics import median
from typing import Sequence


@dataclass(frozen=True)
class TimeBucketMetric:
    """Fixed-interval bucket of distraction minutes and switch counts."""

    bucket_start: datetime
    distraction_minutes: float
    switch_count: int = 0
    top_source: str = ""


@dataclass(frozen=True)
class AnomalyConfig:
    """Sensitivity settings for rolling baseline spike detection."""

    z_threshold: float = 2.2
    mad_multiplier: float = 3.0
    min_baseline_points: int = 4
    min_distraction_minutes: float = 5.0
    min_switch_spike: int = 12
    use_robust_mad: bool = True


@dataclass(frozen=True)
class DistractionAnomaly:
    """Detected distraction or context-switch spike."""

    bucket_start: datetime
    metric: str
    value: float
    baseline: float
    score: float
    severity: str
    top_source: str
    explanation: str


def _mean_std(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return (mean, math.sqrt(var))


def _median_mad(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    med = float(median(values))
    devs = [abs(v - med) for v in values]
    return (med, float(median(devs)))


def _severity(score: float, threshold: float) -> str:
    if score >= threshold * 1.8:
        return "high"
    if score >= threshold * 1.3:
        return "medium"
    return "low"


def _score_value(value: float, history: Sequence[float], cfg: AnomalyConfig) -> tuple[float, float, float]:
    """Return `(baseline, score, threshold)` using MAD or standard z-score."""
    if cfg.use_robust_mad:
        med, mad = _median_mad(history)
        scale = max(1e-6, mad * 1.4826)
        if mad < 1e-6:
            mean, std = _mean_std(history)
            if std < 1e-6:
                score = (value - med) / max(1.0, med * 0.5) if value > med else 0.0
                return (med, score, cfg.mad_multiplier)
            return (mean, (value - mean) / std, cfg.z_threshold)
        return (med, (value - med) / scale, cfg.mad_multiplier)

    mean, std = _mean_std(history)
    if std < 1e-6:
        score = (value - mean) / max(1.0, mean * 0.5) if value > mean else 0.0
        return (mean, score, cfg.z_threshold)
    return (mean, (value - mean) / std, cfg.z_threshold)


def detect_distraction_spikes(
    buckets: Sequence[TimeBucketMetric],
    config: AnomalyConfig | None = None,
) -> list[DistractionAnomaly]:
    """Scan ordered time buckets and flag distraction or switch-rate spikes."""
    cfg = config or AnomalyConfig()
    ordered = sorted(buckets, key=lambda b: b.bucket_start)
    if len(ordered) <= cfg.min_baseline_points:
        return []

    anomalies: list[DistractionAnomaly] = []
    dist_history: list[float] = [max(0.0, b.distraction_minutes) for b in ordered[: cfg.min_baseline_points]]
    switch_history: list[float] = [float(max(0, b.switch_count)) for b in ordered[: cfg.min_baseline_points]]

    for bucket in ordered[cfg.min_baseline_points :]:
        dist_val = max(0.0, bucket.distraction_minutes)
        baseline, score, threshold = _score_value(dist_val, dist_history, cfg)
        if dist_val >= cfg.min_distraction_minutes and score >= threshold:
            sev = _severity(score, threshold)
            source_hint = f" (top: {bucket.top_source})" if bucket.top_source else ""
            anomalies.append(
                DistractionAnomaly(
                    bucket_start=bucket.bucket_start,
                    metric="distraction_minutes",
                    value=round(dist_val, 2),
                    baseline=round(baseline, 2),
                    score=round(score, 3),
                    severity=sev,
                    top_source=bucket.top_source,
                    explanation=f"Distraction rose to {dist_val:.1f}m vs baseline {baseline:.1f}m{source_hint}.",
                )
            )

        sw_val = float(max(0, bucket.switch_count))
        sw_base, sw_score, sw_thresh = _score_value(sw_val, switch_history, cfg)
        if sw_val >= cfg.min_switch_spike and sw_score >= sw_thresh:
            anomalies.append(
                DistractionAnomaly(
                    bucket_start=bucket.bucket_start,
                    metric="switch_count",
                    value=round(sw_val, 1),
                    baseline=round(sw_base, 2),
                    score=round(sw_score, 3),
                    severity=_severity(sw_score, sw_thresh),
                    top_source=bucket.top_source,
                    explanation=f"Context switches surged to {sw_val:.0f} vs baseline {sw_base:.1f}.",
                )
            )

        # Avoid poisoning the baseline with extreme outliers.
        if score < threshold:
            dist_history.append(dist_val)
        if sw_score < sw_thresh:
            switch_history.append(sw_val)

    return anomalies


def summarize_anomalies(anomalies: Sequence[DistractionAnomaly]) -> dict[str, int]:
    """Count anomalies grouped by severity tier."""
    counts = {"high": 0, "medium": 0, "low": 0}
    for anomaly in anomalies:
        counts[anomaly.severity] = counts.get(anomaly.severity, 0) + 1
    return counts
