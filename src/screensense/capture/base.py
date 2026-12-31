"""Capture source protocol, frame envelope schema, and abstract base implementation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable

from screensense.core.exceptions import CaptureError
from screensense.core.models import BoundingBox, CapturedFrame, MonitorInfo


class CaptureBackendState(str, Enum):
    """Lifecycle states reported by a capture source backend."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class CaptureRequest:
    """Parameters describing a single screen frame capture operation."""

    session_id: str
    monitor_id: str | None = None
    region: BoundingBox | None = None
    include_cursor: bool = True
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FrameEnvelope:
    """Captured frame wrapped with backend timing and diagnostic metadata."""

    frame: CapturedFrame
    capture_latency_ms: float
    backend_name: str
    dropped_before: int = 0
    annotations: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.capture_latency_ms < 0.0:
            raise ValueError("capture_latency_ms must be non-negative")
        if self.dropped_before < 0:
            raise ValueError("dropped_before must be non-negative")

    def to_metadata_dict(self) -> dict[str, Any]:
        """Serialize envelope metadata without copying raw pixel bytes."""
        return {
            "frame_id": self.frame.frame_id,
            "session_id": self.frame.session_id,
            "monitor_id": self.frame.monitor_id,
            "timestamp_ms": self.frame.timestamp_ms,
            "sequence": self.frame.sequence,
            "width": self.frame.pixels.width,
            "height": self.frame.pixels.height,
            "pixel_format": self.frame.pixels.pixel_format.value,
            "byte_size": self.frame.byte_size,
            "capture_latency_ms": round(self.capture_latency_ms, 3),
            "backend_name": self.backend_name,
            "dropped_before": self.dropped_before,
            "masked_count": len(self.frame.masked_regions),
            "annotations": dict(self.annotations),
        }


@dataclass(slots=True)
class CaptureStats:
    """Mutable counters tracking capture source health and throughput."""

    frames_emitted: int = 0
    frames_failed: int = 0
    bytes_emitted: int = 0
    total_latency_ms: float = 0.0
    last_error: str | None = None

    @property
    def avg_latency_ms(self) -> float:
        """Mean capture latency across successfully emitted frames."""
        if self.frames_emitted == 0:
            return 0.0
        return self.total_latency_ms / self.frames_emitted

    def record_success(self, envelope: FrameEnvelope) -> None:
        """Record a successfully captured envelope."""
        self.frames_emitted += 1
        self.bytes_emitted += envelope.frame.byte_size
        self.total_latency_ms += envelope.capture_latency_ms

    def record_failure(self, exc: BaseException) -> None:
        """Record a failed capture attempt."""
        self.frames_failed += 1
        self.last_error = str(exc)

    def snapshot(self) -> dict[str, Any]:
        """Return a serializable snapshot of capture statistics."""
        return {
            "frames_emitted": self.frames_emitted,
            "frames_failed": self.frames_failed,
            "bytes_emitted": self.bytes_emitted,
            "avg_latency_ms": round(self.avg_latency_ms, 3),
            "last_error": self.last_error,
        }


@runtime_checkable
class CaptureSource(Protocol):
    """Structural protocol implemented by all ScreenSense capture drivers."""

    @property
    def name(self) -> str:
        """Human-readable driver name."""
        ...

    @property
    def state(self) -> CaptureBackendState:
        """Current lifecycle state of the driver."""
        ...

    def start(self) -> None:
        """Initialize resources and transition to RUNNING."""
        ...

    def stop(self) -> None:
        """Release resources and transition to STOPPED."""
        ...

    def list_monitors(self) -> list[MonitorInfo]:
        """Enumerate available display monitors."""
        ...

    def capture(self, request: CaptureRequest) -> FrameEnvelope:
        """Capture a single screen frame matching the request."""
        ...


class BaseCaptureSource(ABC):
    """Abstract base class managing capture lifecycle, sequence numbers, and stats."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._state = CaptureBackendState.IDLE
        self._sequence = 0
        self._stats = CaptureStats()

    @property
    def name(self) -> str:
        """Driver name."""
        return self._name

    @property
    def state(self) -> CaptureBackendState:
        """Current backend lifecycle state."""
        return self._state

    @property
    def stats(self) -> CaptureStats:
        """Live capture statistics."""
        return self._stats

    def start(self) -> None:
        """Transition the backend into RUNNING state."""
        if self._state is CaptureBackendState.RUNNING:
            return
        self._on_start()
        self._state = CaptureBackendState.RUNNING

    def stop(self) -> None:
        """Transition the backend into STOPPED state."""
        if self._state is CaptureBackendState.STOPPED:
            return
        self._on_stop()
        self._state = CaptureBackendState.STOPPED

    def pause(self) -> None:
        """Pause frame acquisition while retaining backend resources."""
        if self._state is not CaptureBackendState.RUNNING:
            raise CaptureError("Cannot pause a capture source that is not running")
        self._state = CaptureBackendState.PAUSED

    def resume(self) -> None:
        """Resume frame acquisition from PAUSED state."""
        if self._state is not CaptureBackendState.PAUSED:
            raise CaptureError("Cannot resume a capture source that is not paused")
        self._state = CaptureBackendState.RUNNING

    def capture(self, request: CaptureRequest) -> FrameEnvelope:
        """Validate lifecycle state, execute backend capture, and record metrics."""
        if self._state is not CaptureBackendState.RUNNING:
            raise CaptureError(
                f"Capture source {self._name!r} is not running",
                context={"state": self._state.value},
            )
        self._sequence += 1
        try:
            envelope = self._capture_frame(request, self._sequence)
        except Exception as exc:
            self._stats.record_failure(exc)
            raise
        self._stats.record_success(envelope)
        return envelope

    def _on_start(self) -> None:
        """Hook invoked when transitioning to RUNNING."""

    def _on_stop(self) -> None:
        """Hook invoked when transitioning to STOPPED."""

    @abstractmethod
    def list_monitors(self) -> list[MonitorInfo]:
        """Return currently available displays."""

    @abstractmethod
    def _capture_frame(self, request: CaptureRequest, sequence: int) -> FrameEnvelope:
        """Driver-specific single-frame capture implementation."""
