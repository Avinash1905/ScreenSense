"""Layout block segmentation, classification, and reading-order clustering."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from screensense.core.models import BoundingBox, PixelBuffer
from screensense.core.utils import merge_overlapping_bboxes
from screensense.vision.base import BaseVisionProcessor, VisionContext
from screensense.vision.preprocess import to_grayscale


class BlockKind(str, Enum):
    """Heuristic layout block classifications."""

    HEADER = "header"
    FOOTER = "footer"
    SIDEBAR = "sidebar"
    TEXT = "text"
    PANEL = "panel"
    MEDIA = "media"


@dataclass(frozen=True, slots=True)
class LayoutBlock:
    """Segmented visual region on a screen frame with density metadata."""

    block_id: str
    kind: BlockKind
    bounds: BoundingBox
    foreground_density: float
    reading_order: int = 0


@dataclass(frozen=True, slots=True)
class LayoutConfig:
    """Parameters governing projection segmentation and block merging."""

    cell_size: int = 8
    activity_threshold: float = 12.0
    min_block_area: int = 64
    merge_gap: int = 6

    def __post_init__(self) -> None:
        if self.cell_size < 2:
            raise ValueError("cell_size must be >= 2")
        if self.activity_threshold < 0.0:
            raise ValueError("activity_threshold must be non-negative")


def _cell_energy(gray: PixelBuffer, cx: int, cy: int, size: int) -> tuple[float, float]:
    """Return (mean_abs_deviation, dark_fraction) inside a grid cell."""
    x0 = cx * size
    y0 = cy * size
    x1 = min(gray.width, x0 + size)
    y1 = min(gray.height, y0 + size)
    data = gray.data
    values: list[int] = []
    for y in range(y0, y1):
        row_off = y * gray.width
        for x in range(x0, x1):
            values.append(data[row_off + x])
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    mad = sum(abs(v - mean) for v in values) / len(values)
    dark_frac = sum(1 for v in values if v < mean - 10) / len(values)
    return mad, dark_frac


def classify_block(
    box: BoundingBox,
    frame_w: int,
    frame_h: int,
    density: float,
) -> BlockKind:
    """Classify a segmented block using relative position, aspect ratio, and density."""
    width_ratio = box.width / frame_w if frame_w else 0.0
    height_ratio = box.height / frame_h if frame_h else 0.0
    top_ratio = box.y / frame_h if frame_h else 0.0
    bottom_ratio = box.bottom / frame_h if frame_h else 0.0

    if top_ratio <= 0.12 and width_ratio >= 0.45 and height_ratio <= 0.18:
        return BlockKind.HEADER
    if bottom_ratio >= 0.90 and width_ratio >= 0.45 and height_ratio <= 0.15:
        return BlockKind.FOOTER
    if width_ratio <= 0.28 and height_ratio >= 0.45:
        return BlockKind.SIDEBAR
    if density >= 0.45:
        return BlockKind.MEDIA
    if box.width > box.height * 1.4 and height_ratio <= 0.25:
        return BlockKind.TEXT
    return BlockKind.PANEL


def sort_reading_order(blocks: list[LayoutBlock], *, row_tolerance: int = 16) -> list[LayoutBlock]:
    """Sort blocks top-to-bottom, grouping horizontally aligned rows left-to-right."""
    ordered = sorted(blocks, key=lambda b: (b.bounds.y // max(1, row_tolerance), b.bounds.x))
    return [
        LayoutBlock(
            block_id=f"blk-{idx:03d}",
            kind=block.kind,
            bounds=block.bounds,
            foreground_density=block.foreground_density,
            reading_order=idx,
        )
        for idx, block in enumerate(ordered)
    ]


class LayoutSegmenter:
    """Segments a screen frame into classified layout blocks in reading order."""

    def __init__(self, config: LayoutConfig | None = None) -> None:
        self.config = config or LayoutConfig()

    def segment(self, buffer: PixelBuffer) -> list[LayoutBlock]:
        """Extract merged layout blocks from a PixelBuffer."""
        gray = to_grayscale(buffer)
        size = self.config.cell_size
        cols = (gray.width + size - 1) // size
        rows = (gray.height + size - 1) // size

        active_boxes: list[BoundingBox] = []
        cell_densities: dict[tuple[int, int], float] = {}

        for cy in range(rows):
            for cx in range(cols):
                mad, dark_frac = _cell_energy(gray, cx, cy, size)
                if mad >= self.config.activity_threshold:
                    x = cx * size
                    y = cy * size
                    active_boxes.append(
                        BoundingBox(
                            x=x,
                            y=y,
                            width=min(size, gray.width - x),
                            height=min(size, gray.height - y),
                        )
                    )
                    cell_densities[(cx, cy)] = dark_frac

        if not active_boxes:
            return []

        merged = merge_overlapping_bboxes(active_boxes, gap=self.config.merge_gap)
        blocks: list[LayoutBlock] = []
        for idx, box in enumerate(merged):
            if box.area < self.config.min_block_area:
                continue
            cx0, cx1 = box.x // size, max(box.x // size, (box.right - 1) // size)
            cy0, cy1 = box.y // size, max(box.y // size, (box.bottom - 1) // size)
            samples = [
                cell_densities[(cx, cy)]
                for cy in range(cy0, cy1 + 1)
                for cx in range(cx0, cx1 + 1)
                if (cx, cy) in cell_densities
            ]
            density = sum(samples) / len(samples) if samples else 0.0
            kind = classify_block(box, gray.width, gray.height, density)
            blocks.append(
                LayoutBlock(
                    block_id=f"raw-{idx:03d}",
                    kind=kind,
                    bounds=box,
                    foreground_density=round(density, 4),
                    reading_order=idx,
                )
            )
        return sort_reading_order(blocks)


class LayoutProcessor(BaseVisionProcessor[list[LayoutBlock]]):
    """Pipeline step executing LayoutSegmenter and caching blocks in VisionContext."""

    def __init__(self, config: LayoutConfig | None = None) -> None:
        super().__init__(name="layout_segmenter")
        self._segmenter = LayoutSegmenter(config=config)

    def _run(self, context: VisionContext) -> tuple[list[LayoutBlock], dict[str, Any]]:
        source = context.get_artifact("preprocessed_gray", context.frame.pixels)
        blocks = self._segmenter.segment(source)
        context.set_artifact("layout_blocks", blocks)
        return blocks, {"block_count": len(blocks)}
