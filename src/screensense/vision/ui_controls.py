"""Heuristic detector for UI buttons, inputs, dropdowns, and menus."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Sequence

GrayImage = Sequence[Sequence[float]]


class ControlKind(str, Enum):
    """Supported interactive UI control categories."""

    BUTTON = "button"
    INPUT = "input"
    MENU = "menu"
    CHECKBOX = "checkbox"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TextHint:
    """Optional OCR span used to boost control classification confidence."""

    text: str
    x: int
    y: int
    width: int
    height: int

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)


@dataclass(frozen=True)
class ControlBox:
    """Detected UI control bounding box with classification metadata."""

    kind: ControlKind
    x: int
    y: int
    width: int
    height: int
    confidence: float
    label: str = ""
    metadata: dict[str, float | int | str] = field(default_factory=dict)

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height > 0 else 0.0

    def contains_point(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.width and self.y <= py <= self.y + self.height

    def iou(self, other: ControlBox) -> float:
        ax2, ay2 = self.x + self.width, self.y + self.height
        bx2, by2 = other.x + other.width, other.y + other.height
        ix1, iy1 = max(self.x, other.x), max(self.y, other.y)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        if inter == 0:
            return 0.0
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0


@dataclass(frozen=True)
class UIControlConfig:
    """Tuning thresholds for edge-based UI control detection."""

    edge_threshold: float = 28.0
    min_run_length: int = 16
    min_width: int = 14
    min_height: int = 14
    max_height_ratio: float = 0.25
    nms_iou_threshold: float = 0.45
    checkbox_max_size: int = 34
    button_min_aspect: float = 1.3
    input_min_aspect: float = 3.2


def _horizontal_segments(image: GrayImage, threshold: float, min_len: int) -> list[tuple[int, int, int]]:
    """Return `(y, x_start, x_end)` horizontal edge segments."""
    height = len(image)
    if height < 2:
        return []
    width = len(image[0])
    segments: list[tuple[int, int, int]] = []
    for y in range(1, height):
        prev_row, curr_row = image[y - 1], image[y]
        start: int | None = None
        for x in range(width):
            diff = abs(float(curr_row[x]) - float(prev_row[x]))
            if diff >= threshold:
                if start is None:
                    start = x
            elif start is not None:
                if x - start >= min_len:
                    segments.append((y, start, x))
                start = None
        if start is not None and width - start >= min_len:
            segments.append((y, start, width))
    return segments


def _vertical_edge_coverage(image: GrayImage, x: int, y1: int, y2: int, threshold: float) -> float:
    """Fraction of pixels along a vertical edge with gradient above threshold."""
    if y2 <= y1 or x <= 0 or x >= len(image[0]):
        return 0.0
    hits = 0
    total = y2 - y1
    for y in range(y1, y2):
        if abs(float(image[y][x]) - float(image[y][x - 1])) >= threshold:
            hits += 1
    return hits / total


def _interior_variance(image: GrayImage, x: int, y: int, width: int, height: int) -> float:
    """Sampled luminance variance inside a candidate rectangle."""
    step_x = max(1, width // 10)
    step_y = max(1, height // 6)
    samples: list[float] = []
    for sy in range(y + 1, y + height - 1, step_y):
        row = image[sy]
        for sx in range(x + 1, x + width - 1, step_x):
            samples.append(float(row[sx]))
    if len(samples) < 2:
        return 0.0
    mean = sum(samples) / len(samples)
    return sum((v - mean) ** 2 for v in samples) / len(samples)


def _match_label(x: int, y: int, w: int, h: int, hints: Sequence[TextHint]) -> str:
    """Join OCR hints whose centers fall inside the candidate box."""
    box = ControlBox(ControlKind.UNKNOWN, x, y, w, h, 0.0)
    matched = [hint.text.strip() for hint in hints if hint.text.strip() and box.contains_point(*hint.center)]
    return " ".join(matched)


def _classify_box(
    width: int,
    height: int,
    variance: float,
    border_score: float,
    label: str,
    config: UIControlConfig,
) -> tuple[ControlKind, float]:
    """Assign a control kind and calibrated confidence score."""
    aspect = width / height if height > 0 else 0.0
    lower_label = label.lower()
    if width <= config.checkbox_max_size and height <= config.checkbox_max_size and 0.75 <= aspect <= 1.35:
        return ControlKind.CHECKBOX, min(0.95, 0.55 + 0.35 * border_score)
    if any(word in lower_label for word in ("menu", "file", "edit", "view", "help", "settings")) and height <= 46:
        return ControlKind.MENU, min(0.95, 0.6 + 0.3 * border_score)
    if aspect >= config.input_min_aspect and variance < 220.0:
        conf = 0.52 + 0.30 * border_score + (0.08 if not label else 0.04)
        return ControlKind.INPUT, min(0.96, conf)
    if aspect >= config.button_min_aspect and height <= 72:
        conf = 0.50 + 0.28 * border_score + (0.12 if label else 0.0)
        return ControlKind.BUTTON, min(0.96, conf)
    if height > 72 and aspect >= 0.45:
        return ControlKind.MENU, min(0.90, 0.45 + 0.30 * border_score)
    return ControlKind.UNKNOWN, min(0.70, 0.35 + 0.25 * border_score)


def _non_max_suppression(boxes: Sequence[ControlBox], iou_threshold: float) -> list[ControlBox]:
    """Retain highest-confidence boxes while suppressing overlapping duplicates."""
    ordered = sorted(boxes, key=lambda b: (b.confidence, b.area), reverse=True)
    kept: list[ControlBox] = []
    for candidate in ordered:
        if all(candidate.iou(existing) < iou_threshold for existing in kept):
            kept.append(candidate)
    return kept


def detect_ui_controls(
    image: GrayImage,
    text_hints: Sequence[TextHint] = (),
    config: UIControlConfig | None = None,
) -> list[ControlBox]:
    """Detect interactive UI controls in a 2D grayscale luminance matrix."""
    cfg = config or UIControlConfig()
    height = len(image)
    if height < cfg.min_height or not image[0]:
        return []
    width = len(image[0])
    max_height = max(cfg.min_height, int(height * cfg.max_height_ratio))

    segments = _horizontal_segments(image, cfg.edge_threshold, cfg.min_run_length)
    candidates: list[ControlBox] = []
    by_span: dict[tuple[int, int], list[int]] = {}
    for y, x1, x2 in segments:
        key = (x1 // 4, x2 // 4)
        by_span.setdefault(key, []).append(y)

    for (gx1, gx2), ys in by_span.items():
        x1, x2 = gx1 * 4, min(width - 1, gx2 * 4)
        box_w = x2 - x1
        if box_w < cfg.min_width:
            continue
        ys.sort()
        for idx, y1 in enumerate(ys):
            for y2 in ys[idx + 1 :]:
                box_h = y2 - y1
                if box_h < cfg.min_height:
                    continue
                if box_h > max_height:
                    break
                left_cov = _vertical_edge_coverage(image, x1, y1, y2, cfg.edge_threshold)
                right_cov = _vertical_edge_coverage(image, x2, y1, y2, cfg.edge_threshold)
                border_score = (left_cov + right_cov) / 2.0
                if border_score < 0.45:
                    continue
                variance = _interior_variance(image, x1, y1, box_w, box_h)
                label = _match_label(x1, y1, box_w, box_h, text_hints)
                kind, confidence = _classify_box(box_w, box_h, variance, border_score, label, cfg)
                candidates.append(
                    ControlBox(
                        kind=kind,
                        x=x1,
                        y=y1,
                        width=box_w,
                        height=box_h,
                        confidence=round(confidence, 4),
                        label=label,
                        metadata={"border_score": round(border_score, 3), "variance": round(variance, 2)},
                    )
                )
    return _non_max_suppression(candidates, cfg.nms_iou_threshold)


def summarize_controls(controls: Sequence[ControlBox]) -> dict[str, int]:
    """Count detected controls grouped by `ControlKind` value."""
    counts: dict[str, int] = {kind.value: 0 for kind in ControlKind}
    for control in controls:
        counts[control.kind.value] = counts.get(control.kind.value, 0) + 1
    return counts
