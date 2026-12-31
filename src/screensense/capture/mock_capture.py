"""Deterministic mock screen capture driver for testing and development."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from screensense.capture.base import BaseCaptureSource, CaptureRequest, FrameEnvelope
from screensense.core.cache import compute_sha256
from screensense.core.exceptions import MonitorNotFoundError
from screensense.core.models import (
    BoundingBox,
    CapturedFrame,
    MonitorInfo,
    PixelBuffer,
    PixelFormat,
    WindowInfo,
)
from screensense.core.utils import clip_bbox, utc_now_ms


@dataclass(frozen=True, slots=True)
class MockRectElement:
    """Filled rectangle drawn onto a synthetic frame canvas."""

    bounds: BoundingBox
    color: tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class MockCaptureConfig:
    """Configuration controlling synthetic monitor dimensions and scene style."""

    width: int = 320
    height: int = 180
    background_rgb: tuple[int, int, int] = (24, 28, 36)
    animate_cursor: bool = True
    include_header_bar: bool = True
    latency_ms: float = 0.5
    default_app_name: str = "CodeEditor"
    default_window_title: str = "main.py - ScreenSense"


def render_synthetic_frame(
    width: int,
    height: int,
    *,
    background_rgb: tuple[int, int, int] = (24, 28, 36),
    elements: tuple[MockRectElement, ...] = (),
    cursor_pos: tuple[int, int] | None = None,
) -> PixelBuffer:
    """Render a deterministic RGB24 PixelBuffer containing solid rectangles and optional cursor."""
    row_bg = bytes(background_rgb) * width
    canvas = bytearray(row_bg * height)
    stride = width * 3

    for elem in elements:
        box = clip_bbox(elem.bounds, BoundingBox(x=0, y=0, width=width, height=height))
        if box is None:
            continue
        span = bytes(elem.color) * box.width
        for y in range(box.y, box.bottom):
            start = y * stride + box.x * 3
            canvas[start : start + len(span)] = span

    if cursor_pos is not None:
        cx, cy = cursor_pos
        for dy in range(6):
            for dx in range(4):
                px = cx + dx
                py = cy + dy
                if 0 <= px < width and 0 <= py < height and dx <= dy:
                    offset = py * stride + px * 3
                    canvas[offset : offset + 3] = b"\xff\xff\xff"

    return PixelBuffer(
        width=width,
        height=height,
        pixel_format=PixelFormat.RGB24,
        data=bytes(canvas),
        stride=stride,
    )


class MockCaptureSource(BaseCaptureSource):
    """In-memory synthetic screen capture source implementing CaptureSource."""

    def __init__(
        self,
        config: MockCaptureConfig | None = None,
        *,
        monitors: list[MonitorInfo] | None = None,
    ) -> None:
        super().__init__(name="mock_capture")
        self.config = config or MockCaptureConfig()
        self._monitors = (
            list(monitors)
            if monitors is not None
            else [
                MonitorInfo(
                    monitor_id="mon-0",
                    name="Mock Display 1",
                    bounds=BoundingBox(x=0, y=0, width=self.config.width, height=self.config.height),
                    is_primary=True,
                )
            ]
        )
        self._custom_elements: list[MockRectElement] = []
        self._active_window: WindowInfo | None = WindowInfo(
            window_id="win-1",
            app_name=self.config.default_app_name,
            title=self.config.default_window_title,
            bounds=BoundingBox(x=0, y=0, width=self.config.width, height=self.config.height),
            pid=4242,
            is_focused=True,
            monitor_id=self._monitors[0].monitor_id,
        )

    def set_active_window(self, window: WindowInfo | None) -> None:
        """Override the active window reported on subsequently captured frames."""
        self._active_window = window

    def set_scene_elements(self, elements: list[MockRectElement]) -> None:
        """Configure deterministic rectangular blocks drawn into synthetic frames."""
        self._custom_elements = list(elements)

    def list_monitors(self) -> list[MonitorInfo]:
        """Return configured synthetic displays."""
        return list(self._monitors)

    def _resolve_monitor(self, monitor_id: str | None) -> MonitorInfo:
        if monitor_id is None:
            return self._monitors[0]
        for mon in self._monitors:
            if mon.monitor_id == monitor_id:
                return mon
        raise MonitorNotFoundError(
            f"Unknown mock monitor {monitor_id!r}",
            context={"monitor_id": monitor_id},
        )

    def _capture_frame(self, request: CaptureRequest, sequence: int) -> FrameEnvelope:
        mon = self._resolve_monitor(request.monitor_id)
        width = mon.bounds.width
        height = mon.bounds.height
        elements: list[MockRectElement] = []
        if self.config.include_header_bar:
            elements.append(
                MockRectElement(
                    bounds=BoundingBox(x=0, y=0, width=width, height=max(12, height // 12)),
                    color=(46, 54, 72),
                )
            )
            bar_width = max(8, (sequence * 17) % max(16, width - 20))
            elements.append(
                MockRectElement(
                    bounds=BoundingBox(x=8, y=height // 3, width=bar_width, height=max(10, height // 8)),
                    color=(94, 178, 255),
                )
            )
        elements.extend(self._custom_elements)

        cursor = None
        if request.include_cursor and self.config.animate_cursor:
            cursor = ((sequence * 13) % width, (sequence * 7) % height)

        pixels = render_synthetic_frame(
            width,
            height,
            background_rgb=self.config.background_rgb,
            elements=tuple(elements),
            cursor_pos=cursor,
        )
        frame = CapturedFrame(
            frame_id=f"frm-{sequence:06d}-{uuid.uuid4().hex[:6]}",
            session_id=request.session_id,
            monitor_id=mon.monitor_id,
            timestamp_ms=utc_now_ms(),
            sequence=sequence,
            pixels=pixels,
            active_window=self._active_window,
            content_hash=compute_sha256(pixels.data),
            metadata={"synthetic": True, "tags": dict(request.tags)},
        )
        return FrameEnvelope(
            frame=frame,
            capture_latency_ms=self.config.latency_ms,
            backend_name=self.name,
            annotations={"scene_elements": len(elements)},
        )
