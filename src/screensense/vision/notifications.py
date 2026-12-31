"""Notification toast and banner detector using corner diffs and text cues."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

GrayFrame = Sequence[Sequence[float]]


class ToastSeverity(str, Enum):
    """Semantic priority of a detected notification toast."""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    MESSAGE = "message"


@dataclass(frozen=True)
class OCRBlock:
    """Text block associated with a candidate toast region."""

    text: str
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class ToastNotification:
    """Detected notification toast with location, severity, and confidence."""

    x: int
    y: int
    width: int
    height: int
    corner: str
    severity: ToastSeverity
    confidence: float
    text: str
    changed_ratio: float


@dataclass(frozen=True)
class ToastConfig:
    """Geometry and sensitivity parameters for toast detection."""

    pixel_diff_threshold: float = 24.0
    min_changed_ratio: float = 0.12
    corner_width_ratio: float = 0.34
    corner_height_ratio: float = 0.24
    min_box_width: int = 120
    min_box_height: int = 32
    max_box_height_ratio: float = 0.22


_ERROR_WORDS = ("error", "failed", "failure", "crash", "denied", "exception", "timeout")
_WARNING_WORDS = ("warning", "caution", "low battery", "expiring", "retry", "slow")
_SUCCESS_WORDS = ("saved", "completed", "success", "uploaded", "connected", "copied", "done")
_MESSAGE_WORDS = ("sent you", "new message", "replied", "mentioned", "dm", "slack", "teams", "email")


def classify_toast_severity(text: str) -> ToastSeverity:
    """Infer notification severity from OCR text keywords."""
    lower = text.lower()
    if any(word in lower for word in _ERROR_WORDS):
        return ToastSeverity.ERROR
    if any(word in lower for word in _WARNING_WORDS):
        return ToastSeverity.WARNING
    if any(word in lower for word in _SUCCESS_WORDS):
        return ToastSeverity.SUCCESS
    if any(word in lower for word in _MESSAGE_WORDS):
        return ToastSeverity.MESSAGE
    return ToastSeverity.INFO


def _corner_zones(width: int, height: int, cfg: ToastConfig) -> dict[str, tuple[int, int, int, int]]:
    zw = max(1, int(width * cfg.corner_width_ratio))
    zh = max(1, int(height * cfg.corner_height_ratio))
    return {
        "top_right": (max(0, width - zw), 0, zw, zh),
        "bottom_right": (max(0, width - zw), max(0, height - zh), zw, zh),
        "top_left": (0, 0, zw, zh),
        "bottom_left": (0, max(0, height - zh), zw, zh),
    }


def _diff_bounding_box(
    prev_frame: GrayFrame,
    curr_frame: GrayFrame,
    zone: tuple[int, int, int, int],
    threshold: float,
) -> tuple[tuple[int, int, int, int] | None, float]:
    """Find tight bounding box of changed pixels inside a zone."""
    zx, zy, zw, zh = zone
    min_x, min_y = zx + zw, zy + zh
    max_x, max_y = -1, -1
    changed = 0
    total = 0

    for y in range(zy, zy + zh):
        prev_row = prev_frame[y]
        curr_row = curr_frame[y]
        for x in range(zx, zx + zw):
            total += 1
            if abs(float(curr_row[x]) - float(prev_row[x])) >= threshold:
                changed += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    ratio = changed / total if total else 0.0
    if max_x < min_x or max_y < min_y:
        return (None, ratio)
    return ((min_x, min_y, max_x - min_x + 1, max_y - min_y + 1), ratio)


def _extract_zone_text(box: tuple[int, int, int, int], ocr_blocks: Sequence[OCRBlock]) -> str:
    bx, by, bw, bh = box
    snippets: list[str] = []
    for block in ocr_blocks:
        cx = block.x + block.width / 2.0
        cy = block.y + block.height / 2.0
        if bx <= cx <= bx + bw and by <= cy <= by + bh and block.text.strip():
            snippets.append(block.text.strip())
    return " ".join(snippets)


def detect_toasts(
    prev_frame: GrayFrame,
    curr_frame: GrayFrame,
    ocr_blocks: Sequence[OCRBlock] = (),
    config: ToastConfig | None = None,
) -> list[ToastNotification]:
    """Detect newly appeared notification toasts in standard screen corners."""
    cfg = config or ToastConfig()
    height = min(len(prev_frame), len(curr_frame))
    if height == 0 or not prev_frame[0] or not curr_frame[0]:
        return []
    width = min(len(prev_frame[0]), len(curr_frame[0]))
    min_w = min(cfg.min_box_width, max(16, width // 4))
    min_h = min(cfg.min_box_height, max(8, height // 6))
    max_h = max(min_h, int(height * cfg.max_box_height_ratio))

    found: list[ToastNotification] = []
    for corner, zone in _corner_zones(width, height, cfg).items():
        bbox, changed_ratio = _diff_bounding_box(prev_frame, curr_frame, zone, cfg.pixel_diff_threshold)
        if bbox is None or changed_ratio < cfg.min_changed_ratio:
            continue
        bx, by, bw, bh = bbox
        if bw < min_w or bh < min_h or bh > max_h:
            continue
        text = _extract_zone_text(bbox, ocr_blocks)
        severity = classify_toast_severity(text)
        corner_bonus = 0.10 if corner in ("top_right", "bottom_right") else 0.04
        text_bonus = 0.15 if text else 0.0
        confidence = min(0.98, 0.45 + min(0.30, changed_ratio * 0.6) + corner_bonus + text_bonus)
        found.append(
            ToastNotification(
                x=bx,
                y=by,
                width=bw,
                height=bh,
                corner=corner,
                severity=severity,
                confidence=round(confidence, 4),
                text=text,
                changed_ratio=round(changed_ratio, 4),
            )
        )

    found.sort(key=lambda t: t.confidence, reverse=True)
    return found


def is_transient_toast(
    seen_frame_indices: Sequence[int],
    min_frames: int = 1,
    max_frames: int = 12,
) -> bool:
    """Return True if a corner change duration matches an ephemeral toast."""
    if not seen_frame_indices:
        return False
    span = max(seen_frame_indices) - min(seen_frame_indices) + 1
    return min_frames <= span <= max_frames
