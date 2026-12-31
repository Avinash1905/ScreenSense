"""Blank, solid-color, asleep, and lock-screen frame detector."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Sequence

GrayFrame = Sequence[Sequence[float]]

LOCK_TITLE_KEYWORDS = (
    "lock screen",
    "lockapp",
    "windows default lock",
    "screen saver",
    "screensaver",
    "logonui",
    "sign-in",
    "login window",
)


class ScreenState(str, Enum):
    """Classification state of a captured display frame."""

    ACTIVE = "active"
    BLANK_DARK = "blank_dark"
    BLANK_LIGHT = "blank_light"
    SOLID_COLOR = "solid_color"
    LOCKED = "locked"
    LOW_CONTENT = "low_content"


@dataclass(frozen=True)
class BlankScreenConfig:
    """Thresholds controlling blank and lock-screen classification."""

    dark_mean_max: float = 12.0
    light_mean_min: float = 244.0
    solid_std_max: float = 4.5
    low_entropy_max: float = 0.85
    low_edge_density_max: float = 0.012
    lock_edge_density_max: float = 0.035
    edge_threshold: float = 22.0
    sample_stride: int = 2
    bins: int = 16


@dataclass(frozen=True)
class BlankScreenReport:
    """Diagnostic result returned by `inspect_frame`."""

    state: ScreenState
    should_skip: bool
    confidence: float
    mean_luminance: float
    std_luminance: float
    entropy_bits: float
    edge_density: float
    uniform_ratio: float
    reasons: tuple[str, ...]


def _collect_samples(frame: GrayFrame, stride: int) -> list[float]:
    step = max(1, stride)
    samples: list[float] = []
    for y in range(0, len(frame), step):
        row = frame[y]
        for x in range(0, len(row), step):
            samples.append(max(0.0, min(255.0, float(row[x]))))
    return samples


def _entropy(samples: Sequence[float], bins: int) -> tuple[float, float]:
    """Return `(shannon_entropy_bits, max_bin_fraction)`."""
    if not samples:
        return (0.0, 1.0)
    counts = [0] * bins
    scale = bins / 256.0
    for val in samples:
        counts[min(bins - 1, int(val * scale))] += 1
    total = len(samples)
    ent = 0.0
    max_frac = 0.0
    for count in counts:
        if count:
            p = count / total
            ent -= p * math.log2(p)
            if p > max_frac:
                max_frac = p
    return (ent, max_frac)


def _edge_density(frame: GrayFrame, threshold: float, stride: int) -> float:
    """Fraction of sampled pixels exceeding gradient threshold."""
    height = len(frame)
    if height < 2 or not frame[0]:
        return 0.0
    width = len(frame[0])
    step = max(1, stride)
    hits = 0
    total = 0
    for y in range(0, height - 1, step):
        row = frame[y]
        next_row = frame[y + 1]
        for x in range(0, width - 1, step):
            gx = abs(float(row[x + 1]) - float(row[x]))
            gy = abs(float(next_row[x]) - float(row[x]))
            if gx >= threshold or gy >= threshold:
                hits += 1
            total += 1
    return hits / total if total else 0.0


def _title_signals_lock(window_title: str) -> bool:
    if not window_title:
        return False
    lower = window_title.lower()
    return any(keyword in lower for keyword in LOCK_TITLE_KEYWORDS)


def inspect_frame(
    frame: GrayFrame,
    window_title: str = "",
    config: BlankScreenConfig | None = None,
) -> BlankScreenReport:
    """Analyze a grayscale frame and decide whether it is blank or locked."""
    cfg = config or BlankScreenConfig()
    samples = _collect_samples(frame, cfg.sample_stride)
    if not samples:
        return BlankScreenReport(
            state=ScreenState.BLANK_DARK,
            should_skip=True,
            confidence=1.0,
            mean_luminance=0.0,
            std_luminance=0.0,
            entropy_bits=0.0,
            edge_density=0.0,
            uniform_ratio=1.0,
            reasons=("empty_frame",),
        )

    mean = sum(samples) / len(samples)
    variance = sum((v - mean) ** 2 for v in samples) / len(samples)
    std = math.sqrt(variance)
    ent, uniform_ratio = _entropy(samples, cfg.bins)
    edges = _edge_density(frame, cfg.edge_threshold, cfg.sample_stride)
    reasons: list[str] = []

    if _title_signals_lock(window_title):
        reasons.append("lock_window_title")
        return BlankScreenReport(
            state=ScreenState.LOCKED,
            should_skip=True,
            confidence=0.96,
            mean_luminance=round(mean, 3),
            std_luminance=round(std, 3),
            entropy_bits=round(ent, 4),
            edge_density=round(edges, 5),
            uniform_ratio=round(uniform_ratio, 4),
            reasons=tuple(reasons),
        )

    if mean <= cfg.dark_mean_max and std <= cfg.solid_std_max:
        reasons.extend(("near_black_luminance", "low_variance"))
        return BlankScreenReport(
            ScreenState.BLANK_DARK, True, 0.98, round(mean, 3), round(std, 3), round(ent, 4), round(edges, 5), round(uniform_ratio, 4), tuple(reasons)
        )
    if mean >= cfg.light_mean_min and std <= cfg.solid_std_max:
        reasons.extend(("near_white_luminance", "low_variance"))
        return BlankScreenReport(
            ScreenState.BLANK_LIGHT, True, 0.98, round(mean, 3), round(std, 3), round(ent, 4), round(edges, 5), round(uniform_ratio, 4), tuple(reasons)
        )
    if std <= cfg.solid_std_max and uniform_ratio >= 0.94:
        reasons.extend(("low_variance", "dominant_uniform_bin"))
        return BlankScreenReport(
            ScreenState.SOLID_COLOR, True, 0.93, round(mean, 3), round(std, 3), round(ent, 4), round(edges, 5), round(uniform_ratio, 4), tuple(reasons)
        )
    if ent <= cfg.low_entropy_max and edges <= cfg.low_edge_density_max:
        reasons.extend(("low_entropy", "minimal_edges"))
        return BlankScreenReport(
            ScreenState.LOW_CONTENT, True, 0.82, round(mean, 3), round(std, 3), round(ent, 4), round(edges, 5), round(uniform_ratio, 4), tuple(reasons)
        )
    if uniform_ratio >= 0.88 and edges <= cfg.lock_edge_density_max and mean < 65.0:
        reasons.extend(("dark_sparse_overlay", "low_edge_density"))
        return BlankScreenReport(
            ScreenState.LOCKED, True, 0.72, round(mean, 3), round(std, 3), round(ent, 4), round(edges, 5), round(uniform_ratio, 4), tuple(reasons)
        )

    confidence = min(0.99, 0.55 + min(0.4, ent / 8.0) + min(0.2, edges * 2.0))
    return BlankScreenReport(
        state=ScreenState.ACTIVE,
        should_skip=False,
        confidence=round(confidence, 4),
        mean_luminance=round(mean, 3),
        std_luminance=round(std, 3),
        entropy_bits=round(ent, 4),
        edge_density=round(edges, 5),
        uniform_ratio=round(uniform_ratio, 4),
        reasons=("sufficient_visual_information",),
    )


def filter_active_indices(
    frames: Sequence[GrayFrame],
    titles: Sequence[str] | None = None,
    config: BlankScreenConfig | None = None,
) -> list[int]:
    """Return indices of frames classified as active and worth processing."""
    active: list[int] = []
    for idx, frame in enumerate(frames):
        title = titles[idx] if titles and idx < len(titles) else ""
        if not inspect_frame(frame, window_title=title, config=config).should_skip:
            active.append(idx)
    return active
