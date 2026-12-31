"""Core domain models for frames, windows, events, and capture sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PixelFormat(str, Enum):
    """Supported raw pixel encodings for in-memory frames."""

    GRAY8 = "gray8"
    RGB24 = "rgb24"
    RGBA32 = "rgba32"

    @property
    def channels(self) -> int:
        """Return the number of bytes per pixel for this format."""
        if self is PixelFormat.GRAY8:
            return 1
        if self is PixelFormat.RGB24:
            return 3
        return 4


class SessionStatus(str, Enum):
    """Lifecycle states for a ScreenSense capture session."""

    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"


class EventKind(str, Enum):
    """Domain event classifications emitted during capture and vision processing."""

    FRAME_CAPTURED = "frame_captured"
    FRAME_SKIPPED = "frame_skipped"
    FRAME_MASKED = "frame_masked"
    WINDOW_CHANGED = "window_changed"
    DIRTY_REGION = "dirty_region"
    OCR_COMPLETED = "ocr_completed"
    RETENTION_PURGED = "retention_purged"


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Axis-aligned rectangle in pixel coordinates."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("BoundingBox width and height must be non-negative")

    @property
    def right(self) -> int:
        """Right edge coordinate (exclusive)."""
        return self.x + self.width

    @property
    def bottom(self) -> int:
        """Bottom edge coordinate (exclusive)."""
        return self.y + self.height

    @property
    def area(self) -> int:
        """Area in square pixels."""
        return self.width * self.height

    def contains_point(self, px: int, py: int) -> bool:
        """Return True if the point lies inside this bounding box."""
        return self.x <= px < self.right and self.y <= py < self.bottom

    def to_tuple(self) -> tuple[int, int, int, int]:
        """Return coordinates as (x, y, width, height)."""
        return (self.x, self.y, self.width, self.height)


@dataclass(frozen=True, slots=True)
class MonitorInfo:
    """Metadata describing a physical or virtual display monitor."""

    monitor_id: str
    name: str
    bounds: BoundingBox
    scale_factor: float = 1.0
    is_primary: bool = False
    refresh_hz: float = 60.0

    def __post_init__(self) -> None:
        if self.scale_factor <= 0.0:
            raise ValueError("scale_factor must be positive")
        if self.refresh_hz <= 0.0:
            raise ValueError("refresh_hz must be positive")


@dataclass(frozen=True, slots=True)
class WindowInfo:
    """Metadata describing an active or visible desktop window."""

    window_id: str
    app_name: str
    title: str
    bounds: BoundingBox
    pid: int = 0
    is_focused: bool = False
    is_minimized: bool = False
    monitor_id: str | None = None


@dataclass(frozen=True, slots=True)
class PixelBuffer:
    """Raw pixel payload paired with dimensions and format metadata."""

    width: int
    height: int
    pixel_format: PixelFormat
    data: bytes
    stride: int | None = None

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("PixelBuffer dimensions must be positive")
        expected_stride = self.width * self.pixel_format.channels
        actual_stride = expected_stride if self.stride is None else self.stride
        if actual_stride < expected_stride:
            raise ValueError("stride cannot be smaller than width * channels")
        min_bytes = actual_stride * self.height
        if len(self.data) < min_bytes:
            raise ValueError(f"PixelBuffer expected at least {min_bytes} bytes, got {len(self.data)}")
        if self.stride is None:
            object.__setattr__(self, "stride", expected_stride)

    @property
    def byte_size(self) -> int:
        """Total byte size of the backing buffer."""
        return len(self.data)

    def row_slice(self, y: int) -> bytes:
        """Return raw bytes for a single horizontal scanline."""
        if not (0 <= y < self.height):
            raise IndexError(f"Row index out of bounds: {y}")
        assert self.stride is not None
        start = y * self.stride
        return self.data[start : start + self.width * self.pixel_format.channels]


@dataclass(frozen=True, slots=True)
class CapturedFrame:
    """A single captured screen frame with associated context metadata."""

    frame_id: str
    session_id: str
    monitor_id: str
    timestamp_ms: int
    sequence: int
    pixels: PixelBuffer
    active_window: WindowInfo | None = None
    content_hash: str | None = None
    masked_regions: tuple[BoundingBox, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def byte_size(self) -> int:
        """Size of the raw pixel payload in bytes."""
        return self.pixels.byte_size


@dataclass(frozen=True, slots=True)
class OcrToken:
    """Single word or token emitted by an OCR engine."""

    text: str
    bounds: BoundingBox
    confidence: float
    line_index: int = 0
    block_index: int = 0

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("OcrToken confidence must be in [0.0, 1.0]")


@dataclass(frozen=True, slots=True)
class ScreenEvent:
    """Structured event emitted by capture or vision components."""

    event_id: str
    kind: EventKind
    timestamp_ms: int
    session_id: str
    frame_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SessionState:
    """Mutable runtime state of a ScreenSense capture session."""

    session_id: str
    started_at_ms: int
    status: SessionStatus = SessionStatus.CREATED
    ended_at_ms: int | None = None
    frames_captured: int = 0
    frames_skipped: int = 0
    frames_masked: int = 0
    bytes_captured: int = 0

    def record_capture(self, frame: CapturedFrame) -> None:
        """Increment counters for a newly accepted frame."""
        self.frames_captured += 1
        self.bytes_captured += frame.byte_size
        if frame.masked_regions:
            self.frames_masked += 1

    def record_skip(self) -> None:
        """Increment counter for a skipped/deduplicated frame."""
        self.frames_skipped += 1

    def duration_ms(self, now_ms: int) -> int:
        """Compute elapsed session duration in milliseconds."""
        end = self.ended_at_ms if self.ended_at_ms is not None else now_ms
        return max(0, end - self.started_at_ms)

    def to_summary(self, now_ms: int) -> dict[str, Any]:
        """Return a summary dictionary suitable for logging or API responses."""
        return {
            "session_id": self.session_id,
            "status": self.status.value,
            "duration_ms": self.duration_ms(now_ms),
            "frames_captured": self.frames_captured,
            "frames_skipped": self.frames_skipped,
            "frames_masked": self.frames_masked,
            "bytes_captured": self.bytes_captured,
        }
