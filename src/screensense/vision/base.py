"""Vision processor protocol, result envelope, base class, and pipeline runner."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, Protocol, TypeVar, runtime_checkable

from screensense.core.exceptions import VisionError
from screensense.core.models import CapturedFrame

T = TypeVar("T")


@dataclass(slots=True)
class VisionContext:
    """Shared mutable scratchpad passed across vision pipeline stages."""

    frame: CapturedFrame
    artifacts: dict[str, Any] = field(default_factory=dict)
    timings_ms: dict[str, float] = field(default_factory=dict)

    def set_artifact(self, key: str, value: Any) -> None:
        """Store an intermediate artifact produced by a vision step."""
        self.artifacts[key] = value

    def get_artifact(self, key: str, default: Any = None) -> Any:
        """Retrieve an intermediate artifact produced by an earlier step."""
        return self.artifacts.get(key, default)


@dataclass(frozen=True, slots=True)
class VisionResult(Generic[T]):
    """Standard output envelope emitted by a vision processor."""

    processor_name: str
    frame_id: str
    payload: T
    duration_ms: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.duration_ms < 0.0:
            raise ValueError("duration_ms must be non-negative")


@runtime_checkable
class VisionProcessor(Protocol[T]):
    """Structural protocol for composable ScreenSense vision processors."""

    @property
    def name(self) -> str:
        """Unique identifier for the processor."""
        ...

    def process(self, context: VisionContext) -> VisionResult[T]:
        """Run vision analysis against the provided VisionContext."""
        ...


class BaseVisionProcessor(ABC, Generic[T]):
    """Abstract base class adding timing, invocation counting, and error wrapping."""

    def __init__(self, name: str) -> None:
        if not name.strip():
            raise ValueError("Processor name cannot be empty")
        self._name = name.strip()
        self._run_count = 0
        self._total_duration_ms = 0.0

    @property
    def name(self) -> str:
        """Processor identifier."""
        return self._name

    @property
    def run_count(self) -> int:
        """Total number of successful invocations."""
        return self._run_count

    @property
    def avg_duration_ms(self) -> float:
        """Mean execution time in milliseconds across completed runs."""
        return self._total_duration_ms / self._run_count if self._run_count else 0.0

    def process(self, context: VisionContext) -> VisionResult[T]:
        """Time and execute `_run`, wrapping unexpected failures in VisionError."""
        start = time.perf_counter()
        try:
            payload, metadata = self._run(context)
        except VisionError:
            raise
        except Exception as exc:
            raise VisionError(
                f"Vision processor {self._name!r} failed",
                context={"processor": self._name, "frame_id": context.frame.frame_id},
            ) from exc
        duration_ms = (time.perf_counter() - start) * 1000.0
        self._run_count += 1
        self._total_duration_ms += duration_ms
        context.timings_ms[self._name] = duration_ms
        return VisionResult(
            processor_name=self._name,
            frame_id=context.frame.frame_id,
            payload=payload,
            duration_ms=duration_ms,
            metadata=metadata,
        )

    @abstractmethod
    def _run(self, context: VisionContext) -> tuple[T, dict[str, Any]]:
        """Execute processor logic and return (payload, metadata)."""


class VisionPipeline:
    """Executes an ordered sequence of vision processors over a single frame."""

    def __init__(self, processors: Sequence[VisionProcessor[Any]] = ()) -> None:
        self._processors: list[VisionProcessor[Any]] = list(processors)

    @property
    def step_names(self) -> list[str]:
        """Return ordered processor names configured in the pipeline."""
        return [proc.name for proc in self._processors]

    def add_step(self, processor: VisionProcessor[Any]) -> VisionPipeline:
        """Append a vision processor to the end of the pipeline."""
        self._processors.append(processor)
        return self

    def run(self, frame: CapturedFrame) -> tuple[VisionContext, list[VisionResult[Any]]]:
        """Execute all configured steps sequentially against a CapturedFrame."""
        context = VisionContext(frame=frame)
        results: list[VisionResult[Any]] = []
        for proc in self._processors:
            results.append(proc.process(context))
        return context, results
