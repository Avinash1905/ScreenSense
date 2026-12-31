"""Set-of-Mark (SoM) bounding-box annotator and SVG overlay generator."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from typing import Mapping, Sequence

DEFAULT_PALETTE: dict[str, str] = {
    "button": "#2563EB",
    "input": "#059669",
    "menu": "#7C3AED",
    "checkbox": "#D97706",
    "link": "#0284C7",
    "notification": "#DC2626",
    "default": "#E11D48",
}


@dataclass(frozen=True)
class MarkTarget:
    """Input region to be numbered and highlighted in an overlay."""

    x: int
    y: int
    width: int
    height: int
    kind: str = "default"
    label: str = ""
    confidence: float = 1.0


@dataclass(frozen=True)
class AssignedMark:
    """Numbered Set-of-Mark entry with resolved badge geometry."""

    mark_id: int
    target: MarkTarget
    color: str
    badge_x: int
    badge_y: int
    badge_width: int
    badge_height: int


@dataclass(frozen=True)
class OverlayStyle:
    """Visual styling parameters for SoM boxes and numeric badges."""

    stroke_width: int = 2
    badge_height: int = 18
    badge_min_width: int = 22
    char_width: int = 8
    font_size: int = 11
    fill_opacity: float = 0.08
    palette: Mapping[str, str] = field(default_factory=lambda: dict(DEFAULT_PALETTE))


def _clamp_box(target: MarkTarget, canvas_width: int, canvas_height: int) -> MarkTarget:
    x1 = max(0, min(canvas_width, target.x))
    y1 = max(0, min(canvas_height, target.y))
    x2 = max(x1, min(canvas_width, target.x + target.width))
    y2 = max(y1, min(canvas_height, target.y + target.height))
    return MarkTarget(x1, y1, x2 - x1, y2 - y1, target.kind, target.label, target.confidence)


def _rects_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def _place_badge(
    target: MarkTarget,
    badge_w: int,
    badge_h: int,
    canvas_width: int,
    canvas_height: int,
    occupied: Sequence[tuple[int, int, int, int]],
) -> tuple[int, int]:
    """Choose a non-overlapping badge coordinate clamped within the canvas."""
    candidates = [
        (target.x, target.y - badge_h),
        (target.x, target.y),
        (target.x + max(0, target.width - badge_w), target.y - badge_h),
        (target.x, target.y + target.height),
        (target.x + target.width - badge_w, target.y),
    ]
    for cx, cy in candidates:
        px = max(0, min(max(0, canvas_width - badge_w), cx))
        py = max(0, min(max(0, canvas_height - badge_h), cy))
        rect = (px, py, badge_w, badge_h)
        if not any(_rects_overlap(rect, existing) for existing in occupied):
            return (px, py)
    fallback_x = max(0, min(max(0, canvas_width - badge_w), target.x))
    fallback_y = max(0, min(max(0, canvas_height - badge_h), target.y))
    return (fallback_x, fallback_y)


def assign_marks(
    targets: Sequence[MarkTarget],
    canvas_width: int,
    canvas_height: int,
    style: OverlayStyle | None = None,
    start_id: int = 1,
    min_confidence: float = 0.0,
) -> list[AssignedMark]:
    """Sort targets in reading order and assign collision-free mark badges."""
    st = style or OverlayStyle()
    filtered = [
        _clamp_box(t, canvas_width, canvas_height)
        for t in targets
        if t.confidence >= min_confidence and t.width > 0 and t.height > 0
    ]
    ordered = sorted(filtered, key=lambda t: (t.y // 16, t.x, -t.confidence))

    occupied: list[tuple[int, int, int, int]] = []
    assigned: list[AssignedMark] = []
    for offset, target in enumerate(ordered):
        mark_id = start_id + offset
        text_w = len(str(mark_id)) * st.char_width + 10
        badge_w = max(st.badge_min_width, text_w)
        badge_h = st.badge_height
        bx, by = _place_badge(target, badge_w, badge_h, canvas_width, canvas_height, occupied)
        occupied.append((bx, by, badge_w, badge_h))
        color = st.palette.get(target.kind.lower(), st.palette.get("default", DEFAULT_PALETTE["default"]))
        assigned.append(AssignedMark(mark_id, target, color, bx, by, badge_w, badge_h))
    return assigned


def render_svg_overlay(
    marks: Sequence[AssignedMark],
    canvas_width: int,
    canvas_height: int,
    style: OverlayStyle | None = None,
) -> str:
    """Render an inline SVG document drawing numbered boxes over a viewport."""
    st = style or OverlayStyle()
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_width}" height="{canvas_height}" '
        f'viewBox="0 0 {canvas_width} {canvas_height}">',
        '<g font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-weight="700">',
    ]
    for mark in marks:
        t = mark.target
        color = escape(mark.color, quote=True)
        lines.append(
            f'  <rect x="{t.x}" y="{t.y}" width="{t.width}" height="{t.height}" '
            f'fill="{color}" fill-opacity="{st.fill_opacity:.2f}" stroke="{color}" '
            f'stroke-width="{st.stroke_width}" rx="2" />'
        )
        lines.append(
            f'  <rect x="{mark.badge_x}" y="{mark.badge_y}" width="{mark.badge_width}" '
            f'height="{mark.badge_height}" fill="{color}" rx="3" />'
        )
        text_x = mark.badge_x + mark.badge_width / 2.0
        text_y = mark.badge_y + mark.badge_height * 0.72
        lines.append(
            f'  <text x="{text_x:.1f}" y="{text_y:.1f}" fill="#FFFFFF" font-size="{st.font_size}" '
            f'text-anchor="middle">{mark.mark_id}</text>'
        )
    lines.append("</g>")
    lines.append("</svg>")
    return "\n".join(lines)


def build_mark_legend(marks: Sequence[AssignedMark]) -> str:
    """Format a compact prompt legend mapping mark IDs to UI targets."""
    rows: list[str] = []
    for mark in marks:
        t = mark.target
        label = f' "{t.label}"' if t.label else ""
        rows.append(
            f"[{mark.mark_id}] {t.kind}{label} @ ({t.x},{t.y},{t.width}x{t.height}) conf={t.confidence:.2f}"
        )
    return "\n".join(rows)


def lookup_mark(marks: Sequence[AssignedMark], mark_id: int) -> AssignedMark | None:
    """Retrieve an assigned mark by its numeric identifier."""
    for mark in marks:
        if mark.mark_id == mark_id:
            return mark
    return None
