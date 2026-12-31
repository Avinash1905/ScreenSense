"""Scroll-region detection and vertical viewport offset matching."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

GrayFrame = Sequence[Sequence[float]]


@dataclass(frozen=True)
class ScrollRegion:
    """Bounds of the active scrollable content band within a frame."""

    x: int
    y: int
    width: int
    height: int
    static_top: int
    static_bottom: int

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)


@dataclass(frozen=True)
class ViewportMatch:
    """Estimated scroll displacement between two consecutive frames."""

    delta_y: int
    confidence: float
    overlap_ratio: float
    direction: str
    is_jump: bool
    region: ScrollRegion


@dataclass(frozen=True)
class ViewportConfig:
    """Configuration for scroll detection and cross-correlation matching."""

    static_diff_threshold: float = 2.0
    min_region_height: int = 24
    max_shift_ratio: float = 0.65
    min_confidence: float = 0.55
    jump_ratio_threshold: float = 0.5
    sample_stride: int = 2


def _row_signature(frame: GrayFrame, y: int, x_start: int, x_end: int, stride: int) -> tuple[float, float]:
    """Compute `(mean, std)` signature for a frame row slice."""
    vals = [float(frame[y][x]) for x in range(x_start, x_end, max(1, stride))]
    if not vals:
        return (0.0, 0.0)
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / len(vals)
    return (mean, var ** 0.5)


def _row_diff(prev_frame: GrayFrame, curr_frame: GrayFrame, y: int, stride: int) -> float:
    """Mean absolute luminance difference along row `y`."""
    width = min(len(prev_frame[y]), len(curr_frame[y]))
    if width == 0:
        return 0.0
    step = max(1, stride)
    diffs = [abs(float(prev_frame[y][x]) - float(curr_frame[y][x])) for x in range(0, width, step)]
    return sum(diffs) / len(diffs)


def _col_diff(prev_frame: GrayFrame, curr_frame: GrayFrame, x: int, y1: int, y2: int, stride: int) -> float:
    """Mean absolute luminance difference along column `x` within `[y1, y2)`."""
    if y2 <= y1:
        return 0.0
    step = max(1, stride)
    diffs = [abs(float(prev_frame[y][x]) - float(curr_frame[y][x])) for y in range(y1, y2, step)]
    return sum(diffs) / len(diffs) if diffs else 0.0


def detect_scroll_region(
    prev_frame: GrayFrame,
    curr_frame: GrayFrame,
    config: ViewportConfig | None = None,
) -> ScrollRegion:
    """Locate the primary moving content region excluding static chrome."""
    cfg = config or ViewportConfig()
    height = min(len(prev_frame), len(curr_frame))
    if height == 0 or not prev_frame[0] or not curr_frame[0]:
        return ScrollRegion(0, 0, 0, 0, 0, 0)
    width = min(len(prev_frame[0]), len(curr_frame[0]))

    changing_rows = [
        y for y in range(height) if _row_diff(prev_frame, curr_frame, y, cfg.sample_stride) > cfg.static_diff_threshold
    ]
    if not changing_rows:
        return ScrollRegion(0, 0, width, height, 0, 0)

    top = changing_rows[0]
    bottom = changing_rows[-1] + 1
    if bottom - top < cfg.min_region_height:
        return ScrollRegion(0, 0, width, height, 0, 0)

    changing_cols = [
        x
        for x in range(width)
        if _col_diff(prev_frame, curr_frame, x, top, bottom, cfg.sample_stride) > cfg.static_diff_threshold
    ]
    if not changing_cols:
        left, right = 0, width
    else:
        left, right = changing_cols[0], changing_cols[-1] + 1

    return ScrollRegion(
        x=left,
        y=top,
        width=max(1, right - left),
        height=bottom - top,
        static_top=top,
        static_bottom=height - bottom,
    )


def _signature_correlation(
    sig_a: Sequence[tuple[float, float]],
    sig_b: Sequence[tuple[float, float]],
    shift: int,
) -> float:
    """Compute similarity in `[0, 1]` between shifted row signature sequences."""
    n = min(len(sig_a), len(sig_b))
    start_a = max(0, shift)
    end_a = min(n, n + shift)
    count = end_a - start_a
    if count < 4:
        return 0.0
    total_err = 0.0
    for idx in range(start_a, end_a):
        ma, sa = sig_a[idx]
        mb, sb = sig_b[idx - shift]
        total_err += abs(ma - mb) * 0.65 + abs(sa - sb) * 0.35
    mae = total_err / count
    return max(0.0, min(1.0, 1.0 - mae / 128.0))


def _row_band_error(
    prev_frame: GrayFrame,
    curr_frame: GrayFrame,
    region: ScrollRegion,
    shift: int,
    stride: int,
) -> float:
    """Average pixel error across overlapping rows for a candidate vertical shift."""
    y_start = region.y + max(0, shift)
    y_end = region.y + region.height + min(0, shift)
    if y_end - y_start < 4:
        return 255.0
    step_y = max(1, (y_end - y_start) // 24)
    step_x = max(1, stride * 2)
    err_sum = 0.0
    count = 0
    for y in range(y_start, y_end, step_y):
        prev_row = prev_frame[y]
        curr_row = curr_frame[y - shift]
        for x in range(region.x, region.x + region.width, step_x):
            err_sum += abs(float(prev_row[x]) - float(curr_row[x]))
            count += 1
    return err_sum / count if count else 255.0


def match_viewport(
    prev_frame: GrayFrame,
    curr_frame: GrayFrame,
    config: ViewportConfig | None = None,
) -> ViewportMatch:
    """Estimate vertical scroll offset between `prev_frame` and `curr_frame`."""
    cfg = config or ViewportConfig()
    region = detect_scroll_region(prev_frame, curr_frame, cfg)
    if region.height < cfg.min_region_height or region.width <= 0:
        return ViewportMatch(0, 1.0, 1.0, "static", False, region)

    x_end = region.x + region.width
    sig_prev = [_row_signature(prev_frame, y, region.x, x_end, cfg.sample_stride) for y in range(region.y, region.y + region.height)]
    sig_curr = [_row_signature(curr_frame, y, region.x, x_end, cfg.sample_stride) for y in range(region.y, region.y + region.height)]

    max_shift = max(1, int(region.height * cfg.max_shift_ratio))
    candidates: list[tuple[float, int]] = []
    for shift in range(-max_shift, max_shift + 1):
        score = _signature_correlation(sig_prev, sig_curr, shift)
        candidates.append((score, shift))
    candidates.sort(reverse=True)

    best_shift = 0
    best_score = -1.0
    for _, shift in candidates[:7]:
        mae = _row_band_error(prev_frame, curr_frame, region, shift, cfg.sample_stride)
        pixel_score = max(0.0, min(1.0, 1.0 - mae / 128.0))
        if pixel_score > best_score:
            best_score = pixel_score
            best_shift = shift

    overlap = max(0.0, (region.height - abs(best_shift)) / region.height)
    if best_score < cfg.min_confidence:
        return ViewportMatch(0, round(best_score, 4), 0.0, "reset", True, region)

    if best_shift > 0:
        direction = "down"
    elif best_shift < 0:
        direction = "up"
    else:
        direction = "static"

    is_jump = abs(best_shift) >= region.height * cfg.jump_ratio_threshold
    return ViewportMatch(
        delta_y=best_shift,
        confidence=round(best_score, 4),
        overlap_ratio=round(overlap, 4),
        direction=direction,
        is_jump=is_jump,
        region=region,
    )


def estimate_scroll_chain(
    frames: Sequence[GrayFrame],
    config: ViewportConfig | None = None,
) -> list[ViewportMatch]:
    """Compute pairwise viewport matches across an ordered sequence of frames."""
    if len(frames) < 2:
        return []
    return [match_viewport(frames[i - 1], frames[i], config) for i in range(1, len(frames))]
