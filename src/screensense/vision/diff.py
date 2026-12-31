"""Pixel differencing and dirty-region bounding box detection."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from screensense.core.models import BoundingBox, PixelBuffer
from screensense.core.utils import merge_overlapping_bboxes
from screensense.vision.base import BaseVisionProcessor, VisionContext
from screensense.vision.preprocess import to_grayscale


@dataclass(frozen=True, slots=True)
class DiffConfig:
    """Thresholds controlling pixel change detection and region clustering."""

    pixel_threshold: int = 18
    block_size: int = 16
    min_changed_pixels_per_block: int = 3
    merge_gap: int = 4

    def __post_init__(self) -> None:
        if not (0 <= self.pixel_threshold <= 255):
            raise ValueError("pixel_threshold must be in [0, 255]")
        if self.block_size < 1:
            raise ValueError("block_size must be >= 1")
        if self.min_changed_pixels_per_block < 1:
            raise ValueError("min_changed_pixels_per_block must be >= 1")


@dataclass(frozen=True, slots=True)
class DirtyRegion:
    """Detected contiguous region containing visual changes between frames."""

    bounds: BoundingBox
    changed_blocks: int
    change_density: float


@dataclass(frozen=True, slots=True)
class DiffResult:
    """Summary of visual differences between two consecutive frames."""

    changed_pixels: int
    total_pixels: int
    change_ratio: float
    dirty_regions: tuple[DirtyRegion, ...]
    mean_abs_diff: float


def _cluster_dirty_blocks(
    dirty_grid: list[list[bool]],
    *,
    block_size: int,
    width: int,
    height: int,
    merge_gap: int,
) -> list[DirtyRegion]:
    rows = len(dirty_grid)
    cols = len(dirty_grid[0]) if rows else 0
    visited = [[False] * cols for _ in range(rows)]
    raw_regions: list[tuple[BoundingBox, int]] = []

    for ry in range(rows):
        for rx in range(cols):
            if not dirty_grid[ry][rx] or visited[ry][rx]:
                continue
            queue: deque[tuple[int, int]] = deque([(rx, ry)])
            visited[ry][rx] = True
            min_x = max_x = rx
            min_y = max_y = ry
            blocks = 0
            while queue:
                cx, cy = queue.popleft()
                blocks += 1
                min_x = min(min_x, cx)
                max_x = max(max_x, cx)
                min_y = min(min_y, cy)
                max_y = max(max_y, cy)
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < cols and 0 <= ny < rows and dirty_grid[ny][nx] and not visited[ny][nx]:
                        visited[ny][nx] = True
                        queue.append((nx, ny))
            left = min_x * block_size
            top = min_y * block_size
            right = min(width, (max_x + 1) * block_size)
            bottom = min(height, (max_y + 1) * block_size)
            raw_regions.append((BoundingBox(x=left, y=top, width=right - left, height=bottom - top), blocks))

    if not raw_regions:
        return []
    merged_boxes = merge_overlapping_bboxes([r[0] for r in raw_regions], gap=merge_gap)
    results: list[DirtyRegion] = []
    for box in merged_boxes:
        blocks = sum(
            count
            for rbox, count in raw_regions
            if box.x <= rbox.x and box.y <= rbox.y and rbox.right <= box.right and rbox.bottom <= box.bottom
        )
        grid_cells = max(1, ((box.width + block_size - 1) // block_size) * ((box.height + block_size - 1) // block_size))
        results.append(DirtyRegion(bounds=box, changed_blocks=blocks, change_density=min(1.0, blocks / grid_cells)))
    return results


def compute_frame_diff(
    previous: PixelBuffer,
    current: PixelBuffer,
    config: DiffConfig | None = None,
) -> DiffResult:
    """Compare two frames and return changed ratio plus clustered dirty regions."""
    cfg = config or DiffConfig()
    prev_gray = to_grayscale(previous)
    curr_gray = to_grayscale(current)
    width, height = curr_gray.width, curr_gray.height
    total_pixels = width * height

    if prev_gray.width != width or prev_gray.height != height:
        full_box = BoundingBox(x=0, y=0, width=width, height=height)
        return DiffResult(
            changed_pixels=total_pixels,
            total_pixels=total_pixels,
            change_ratio=1.0,
            dirty_regions=(DirtyRegion(bounds=full_box, changed_blocks=1, change_density=1.0),),
            mean_abs_diff=255.0,
        )

    cols = (width + cfg.block_size - 1) // cfg.block_size
    rows = (height + cfg.block_size - 1) // cfg.block_size
    block_hits = [[0] * cols for _ in range(rows)]
    prev_data = prev_gray.data
    curr_data = curr_gray.data
    changed_pixels = 0
    total_abs = 0

    for y in range(height):
        row_off = y * width
        by = y // cfg.block_size
        for x in range(width):
            idx = row_off + x
            delta = abs(curr_data[idx] - prev_data[idx])
            total_abs += delta
            if delta >= cfg.pixel_threshold:
                changed_pixels += 1
                block_hits[by][x // cfg.block_size] += 1

    dirty_grid = [
        [hits >= cfg.min_changed_pixels_per_block for hits in row]
        for row in block_hits
    ]
    regions = _cluster_dirty_blocks(
        dirty_grid,
        block_size=cfg.block_size,
        width=width,
        height=height,
        merge_gap=cfg.merge_gap,
    )
    return DiffResult(
        changed_pixels=changed_pixels,
        total_pixels=total_pixels,
        change_ratio=changed_pixels / total_pixels if total_pixels else 0.0,
        dirty_regions=tuple(regions),
        mean_abs_diff=total_abs / total_pixels if total_pixels else 0.0,
    )


class FrameDiffDetector(BaseVisionProcessor[DiffResult]):
    """Stateful vision processor tracking dirty regions against the last seen frame per monitor."""

    def __init__(self, config: DiffConfig | None = None) -> None:
        super().__init__(name="frame_diff")
        self.config = config or DiffConfig()
        self._last_frames: dict[str, PixelBuffer] = {}

    def reset(self, monitor_id: str | None = None) -> None:
        """Clear cached reference frames."""
        if monitor_id is None:
            self._last_frames.clear()
        else:
            self._last_frames.pop(monitor_id, None)

    def _run(self, context: VisionContext) -> tuple[DiffResult, dict[str, Any]]:
        frame = context.frame
        previous = self._last_frames.get(frame.monitor_id)
        self._last_frames[frame.monitor_id] = frame.pixels
        if previous is None:
            full = BoundingBox(x=0, y=0, width=frame.pixels.width, height=frame.pixels.height)
            total = frame.pixels.width * frame.pixels.height
            diff = DiffResult(
                changed_pixels=total,
                total_pixels=total,
                change_ratio=1.0,
                dirty_regions=(DirtyRegion(bounds=full, changed_blocks=1, change_density=1.0),),
                mean_abs_diff=255.0,
            )
        else:
            diff = compute_frame_diff(previous, frame.pixels, self.config)
        context.set_artifact("diff_result", diff)
        return diff, {"dirty_region_count": len(diff.dirty_regions), "is_initial": previous is None}
