"""Color histogram analysis, theme polarity, and dark-mode detection."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Sequence

RGBPixel = tuple[int, int, int]


@dataclass(frozen=True)
class ColorHistogram:
    """Binned RGB and luminance distributions for a screen capture."""

    bins: int
    red: tuple[float, ...]
    green: tuple[float, ...]
    blue: tuple[float, ...]
    luminance: tuple[float, ...]
    pixel_count: int
    mean_luminance: float
    std_luminance: float
    mean_saturation: float

    @property
    def dark_pixel_ratio(self) -> float:
        cutoff = max(1, int(self.bins * 0.35))
        return sum(self.luminance[:cutoff])

    @property
    def bright_pixel_ratio(self) -> float:
        cutoff = min(self.bins - 1, int(self.bins * 0.65))
        return sum(self.luminance[cutoff:])


@dataclass(frozen=True)
class ThemeDetection:
    """Classified display theme mode and supporting statistics."""

    mode: str
    is_dark_mode: bool
    confidence: float
    mean_luminance: float
    dark_ratio: float
    bright_ratio: float
    contrast_ratio: float


def _clamp_byte(value: float) -> int:
    return max(0, min(255, int(round(value))))


def _pixel_luminance(r: int, g: int, b: int) -> float:
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _pixel_saturation(r: int, g: int, b: int) -> float:
    high = max(r, g, b)
    low = min(r, g, b)
    return 0.0 if high == 0 else (high - low) / high


def compute_histogram(pixels: Iterable[RGBPixel], bins: int = 16) -> ColorHistogram:
    """Build normalized RGB and Rec.709 luminance histograms."""
    if bins < 2:
        raise ValueError("bins must be at least 2")

    r_counts = [0] * bins
    g_counts = [0] * bins
    b_counts = [0] * bins
    l_counts = [0] * bins
    total = 0
    lum_sum = 0.0
    lum_sq_sum = 0.0
    sat_sum = 0.0
    scale = bins / 256.0

    for raw_r, raw_g, raw_b in pixels:
        r, g, b = _clamp_byte(raw_r), _clamp_byte(raw_g), _clamp_byte(raw_b)
        lum = _pixel_luminance(r, g, b)
        r_counts[min(bins - 1, int(r * scale))] += 1
        g_counts[min(bins - 1, int(g * scale))] += 1
        b_counts[min(bins - 1, int(b * scale))] += 1
        l_counts[min(bins - 1, int(lum * scale))] += 1
        lum_sum += lum
        lum_sq_sum += lum * lum
        sat_sum += _pixel_saturation(r, g, b)
        total += 1

    if total == 0:
        zeros = tuple(0.0 for _ in range(bins))
        return ColorHistogram(bins, zeros, zeros, zeros, zeros, 0, 0.0, 0.0, 0.0)

    mean_lum = lum_sum / total
    variance = max(0.0, lum_sq_sum / total - mean_lum * mean_lum)
    return ColorHistogram(
        bins=bins,
        red=tuple(c / total for c in r_counts),
        green=tuple(c / total for c in g_counts),
        blue=tuple(c / total for c in b_counts),
        luminance=tuple(c / total for c in l_counts),
        pixel_count=total,
        mean_luminance=round(mean_lum, 3),
        std_luminance=round(math.sqrt(variance), 3),
        mean_saturation=round(sat_sum / total, 4),
    )


def compute_histogram_from_grid(grid: Sequence[Sequence[RGBPixel]], bins: int = 16, stride: int = 1) -> ColorHistogram:
    """Compute a `ColorHistogram` from a 2D image grid with optional subsampling."""
    step = max(1, stride)
    sampled = (
        row[x]
        for y, row in enumerate(grid)
        if y % step == 0
        for x in range(0, len(row), step)
    )
    return compute_histogram(sampled, bins=bins)


def _quantile_luminance(hist: ColorHistogram, quantile: float) -> float:
    """Approximate luminance value at a given cumulative quantile in `[0, 1]`."""
    cumulative = 0.0
    bin_width = 256.0 / hist.bins
    for idx, prob in enumerate(hist.luminance):
        cumulative += prob
        if cumulative >= quantile:
            return (idx + 0.5) * bin_width
    return 255.0


def detect_dark_mode(hist: ColorHistogram, dark_threshold: float = 0.55) -> ThemeDetection:
    """Classify whether a captured frame uses dark mode, light mode, or mixed theme."""
    if hist.pixel_count == 0:
        return ThemeDetection("unknown", False, 0.0, 0.0, 0.0, 0.0, 1.0)

    dark_ratio = hist.dark_pixel_ratio
    bright_ratio = hist.bright_pixel_ratio
    p10 = _quantile_luminance(hist, 0.10)
    p90 = _quantile_luminance(hist, 0.90)
    contrast_ratio = (p90 + 12.75) / (p10 + 12.75)

    dark_score = 0.55 * dark_ratio + 0.45 * max(0.0, 1.0 - hist.mean_luminance / 145.0)
    light_score = 0.55 * bright_ratio + 0.45 * max(0.0, (hist.mean_luminance - 110.0) / 145.0)

    if dark_score >= dark_threshold and dark_score >= light_score + 0.08:
        mode = "dark"
        is_dark = True
        confidence = min(0.99, 0.5 + (dark_score - light_score))
    elif light_score >= dark_threshold and light_score >= dark_score + 0.08:
        mode = "light"
        is_dark = False
        confidence = min(0.99, 0.5 + (light_score - dark_score))
    else:
        mode = "mixed"
        is_dark = hist.mean_luminance < 112.0
        confidence = min(0.80, 0.45 + abs(dark_score - light_score))

    return ThemeDetection(
        mode=mode,
        is_dark_mode=is_dark,
        confidence=round(confidence, 4),
        mean_luminance=hist.mean_luminance,
        dark_ratio=round(dark_ratio, 4),
        bright_ratio=round(bright_ratio, 4),
        contrast_ratio=round(contrast_ratio, 3),
    )


def _kl_divergence(p: Sequence[float], q: Sequence[float]) -> float:
    eps = 1e-12
    total = 0.0
    for pv, qv in zip(p, q):
        if pv > 0.0:
            total += pv * math.log((pv + eps) / (qv + eps), 2)
    return total


def jensen_shannon_distance(hist_a: ColorHistogram, hist_b: ColorHistogram) -> float:
    """Symmetric distance in `[0, 1]` between two luminance histograms."""
    if hist_a.bins != hist_b.bins:
        raise ValueError("Histograms must share the same bin count")
    mid = [(a + b) / 2.0 for a, b in zip(hist_a.luminance, hist_b.luminance)]
    jsd = 0.5 * (_kl_divergence(hist_a.luminance, mid) + _kl_divergence(hist_b.luminance, mid))
    return round(math.sqrt(max(0.0, min(1.0, jsd))), 6)


def dominant_channel(hist: ColorHistogram) -> str:
    """Return the dominant RGB channel name based on expected bin intensity."""
    def _mean(dist: Sequence[float]) -> float:
        return sum((idx + 0.5) * prob for idx, prob in enumerate(dist)) / hist.bins

    means = {"red": _mean(hist.red), "green": _mean(hist.green), "blue": _mean(hist.blue)}
    top = max(means, key=means.__getitem__)
    spread = max(means.values()) - min(means.values())
    return "neutral" if spread < 0.04 else top


def histogram_entropy(distribution: Sequence[float]) -> float:
    """Shannon entropy (in bits) of a normalized histogram vector."""
    return round(-sum(p * math.log2(p) for p in distribution if p > 0.0), 4)
