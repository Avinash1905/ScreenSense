"""Zero-mean normalized cross-correlation matcher for recurring UI icons."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

GrayPatch = Sequence[Sequence[float]]


@dataclass(frozen=True)
class IconTemplate:
    """Named grayscale icon patch used for template matching."""

    name: str
    patch: GrayPatch
    threshold: float = 0.80
    category: str = "icon"

    @property
    def height(self) -> int:
        return len(self.patch)

    @property
    def width(self) -> int:
        return len(self.patch[0]) if self.patch else 0


@dataclass(frozen=True)
class TemplateHit:
    """Detected icon match location and correlation score."""

    name: str
    category: str
    x: int
    y: int
    width: int
    height: int
    score: float

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def iou(self, other: TemplateHit) -> float:
        ax2, ay2 = self.x + self.width, self.y + self.height
        bx2, by2 = other.x + other.width, other.y + other.height
        ix1, iy1 = max(self.x, other.x), max(self.y, other.y)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        if inter == 0:
            return 0.0
        area_a = self.width * self.height
        area_b = other.width * other.height
        union = area_a + area_b - inter
        return inter / union if union > 0 else 0.0


def _flatten_zero_mean(patch: GrayPatch) -> tuple[list[float], float]:
    """Return zero-mean values and L2 norm for a 2D grayscale patch."""
    values = [float(cell) for row in patch for cell in row]
    if not values:
        return ([], 0.0)
    mean = sum(values) / len(values)
    centered = [v - mean for v in values]
    norm = math.sqrt(sum(v * v for v in centered))
    return (centered, norm)


def _ncc_at(
    frame: GrayPatch,
    x: int,
    y: int,
    width: int,
    height: int,
    tpl_centered: Sequence[float],
    tpl_norm: float,
) -> float:
    """Compute zero-mean normalized cross-correlation at top-left `(x, y)`."""
    if tpl_norm <= 1e-9:
        return 0.0
    count = width * height
    total = 0.0
    for dy in range(height):
        row = frame[y + dy]
        for dx in range(width):
            total += float(row[x + dx])
    mean = total / count

    dot = 0.0
    win_sq = 0.0
    idx = 0
    for dy in range(height):
        row = frame[y + dy]
        for dx in range(width):
            val = float(row[x + dx]) - mean
            dot += val * tpl_centered[idx]
            win_sq += val * val
            idx += 1
    win_norm = math.sqrt(win_sq)
    if win_norm <= 1e-9:
        return 0.0
    return dot / (win_norm * tpl_norm)


def _suppress_overlaps(hits: Sequence[TemplateHit], iou_threshold: float) -> list[TemplateHit]:
    ordered = sorted(hits, key=lambda h: h.score, reverse=True)
    kept: list[TemplateHit] = []
    for candidate in ordered:
        if all(candidate.iou(existing) < iou_threshold for existing in kept):
            kept.append(candidate)
    return kept


def match_template(
    frame: GrayPatch,
    template: IconTemplate,
    stride: int = 1,
    max_hits: int = 10,
    iou_threshold: float = 0.35,
    region: tuple[int, int, int, int] | None = None,
) -> list[TemplateHit]:
    """Find occurrences of a single `IconTemplate` inside `frame`."""
    frame_h = len(frame)
    frame_w = len(frame[0]) if frame_h else 0
    tpl_h, tpl_w = template.height, template.width
    if tpl_h == 0 or tpl_w == 0 or frame_h < tpl_h or frame_w < tpl_w:
        return []

    if region is None:
        rx, ry, rw, rh = 0, 0, frame_w, frame_h
    else:
        rx, ry, rw, rh = region
        rx = max(0, rx)
        ry = max(0, ry)
        rw = min(frame_w - rx, rw)
        rh = min(frame_h - ry, rh)
    if rw < tpl_w or rh < tpl_h:
        return []

    tpl_centered, tpl_norm = _flatten_zero_mean(template.patch)
    step = max(1, stride)
    candidates: list[TemplateHit] = []
    max_y = ry + rh - tpl_h
    max_x = rx + rw - tpl_w

    for y in range(ry, max_y + 1, step):
        for x in range(rx, max_x + 1, step):
            score = _ncc_at(frame, x, y, tpl_w, tpl_h, tpl_centered, tpl_norm)
            if score >= template.threshold:
                candidates.append(
                    TemplateHit(
                        name=template.name,
                        category=template.category,
                        x=x,
                        y=y,
                        width=tpl_w,
                        height=tpl_h,
                        score=round(score, 4),
                    )
                )

    return _suppress_overlaps(candidates, iou_threshold)[: max(1, max_hits)]


class IconRegistry:
    """In-memory catalog of recurring UI icon templates."""

    def __init__(self) -> None:
        self._templates: dict[str, IconTemplate] = {}

    def register(self, template: IconTemplate) -> None:
        if template.height == 0 or template.width == 0:
            raise ValueError("Template patch must be non-empty")
        self._templates[template.name] = template

    def remove(self, name: str) -> bool:
        return self._templates.pop(name, None) is not None

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._templates))

    def scan(
        self,
        frame: GrayPatch,
        stride: int = 1,
        max_hits_per_icon: int = 5,
        iou_threshold: float = 0.35,
        region: tuple[int, int, int, int] | None = None,
    ) -> list[TemplateHit]:
        """Search `frame` for all registered icons and sort hits by score."""
        all_hits: list[TemplateHit] = []
        for template in self._templates.values():
            all_hits.extend(
                match_template(
                    frame,
                    template,
                    stride=stride,
                    max_hits=max_hits_per_icon,
                    iou_threshold=iou_threshold,
                    region=region,
                )
            )
        all_hits.sort(key=lambda h: (-h.score, h.y, h.x))
        return all_hits
