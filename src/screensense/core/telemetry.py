"""In-process telemetry metrics and lightweight tracing spans."""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any


def _normalize_labels(labels: Mapping[str, str] | None) -> tuple[tuple[str, str], ...]:
    """Convert label mapping into a canonical sorted tuple."""
    if not labels:
        return ()
    return tuple(sorted((str(k), str(v)) for k, v in labels.items()))


def _format_labels(labels: tuple[tuple[str, str], ...]) -> str:
    """Render metric labels in Prometheus text format."""
    if not labels:
        return ""
    inner = ",".join(f'{k}="{v.replace(chr(34), chr(92) + chr(34))}"' for k, v in labels)
    return f"{{{inner}}}"


@dataclass(frozen=True, slots=True)
class HistogramStats:
    """Summary statistics computed from recorded histogram observations."""

    count: int
    total: float
    min_value: float
    max_value: float
    mean: float
    p50: float
    p95: float
    p99: float


@dataclass(slots=True)
class TraceSpan:
    """Lightweight tracing span recording timing, tags, and status."""

    name: str
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    parent_span_id: str | None = None
    start_ns: int = field(default_factory=time.perf_counter_ns)
    end_ns: int | None = None
    tags: dict[str, Any] = field(default_factory=dict)
    status: str = "ok"
    error_message: str | None = None

    def set_tag(self, key: str, value: Any) -> None:
        """Attach a metadata tag to the span."""
        self.tags[key] = value

    def finish(self, *, error: BaseException | None = None) -> None:
        """Close the span and optionally record an error."""
        if self.end_ns is None:
            self.end_ns = time.perf_counter_ns()
        if error is not None:
            self.status = "error"
            self.error_message = str(error)

    @property
    def duration_ms(self) -> float:
        """Elapsed span duration in milliseconds."""
        end = time.perf_counter_ns() if self.end_ns is None else self.end_ns
        return max(0.0, (end - self.start_ns) / 1_000_000.0)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the span into a plain dictionary."""
        return {
            "name": self.name,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "duration_ms": round(self.duration_ms, 4),
            "status": self.status,
            "error_message": self.error_message,
            "tags": dict(self.tags),
        }


class Counter:
    """Monotonically increasing labeled counter."""

    def __init__(self, name: str, description: str = "") -> None:
        self.name = name
        self.description = description
        self._values: dict[tuple[tuple[str, str], ...], float] = {}
        self._lock = threading.Lock()

    def inc(self, amount: float = 1.0, labels: Mapping[str, str] | None = None) -> float:
        """Increment the counter by a non-negative amount."""
        if amount < 0:
            raise ValueError("Counter increment must be non-negative")
        key = _normalize_labels(labels)
        with self._lock:
            new_val = self._values.get(key, 0.0) + amount
            self._values[key] = new_val
            return new_val

    def get(self, labels: Mapping[str, str] | None = None) -> float:
        """Read the current value for a label set."""
        key = _normalize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def items(self) -> list[tuple[tuple[tuple[str, str], ...], float]]:
        """Return a snapshot list of (labels, value) entries."""
        with self._lock:
            return list(self._values.items())


class Gauge:
    """Labeled gauge supporting arbitrary numeric updates."""

    def __init__(self, name: str, description: str = "") -> None:
        self.name = name
        self.description = description
        self._values: dict[tuple[tuple[str, str], ...], float] = {}
        self._lock = threading.Lock()

    def set(self, value: float, labels: Mapping[str, str] | None = None) -> None:
        """Set the gauge to an exact value."""
        key = _normalize_labels(labels)
        with self._lock:
            self._values[key] = value

    def add(self, delta: float, labels: Mapping[str, str] | None = None) -> float:
        """Adjust the gauge by a signed delta."""
        key = _normalize_labels(labels)
        with self._lock:
            new_val = self._values.get(key, 0.0) + delta
            self._values[key] = new_val
            return new_val

    def get(self, labels: Mapping[str, str] | None = None) -> float:
        """Read the current gauge value."""
        key = _normalize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def items(self) -> list[tuple[tuple[tuple[str, str], ...], float]]:
        """Return a snapshot list of (labels, value) entries."""
        with self._lock:
            return list(self._values.items())


class Histogram:
    """Bounded sample histogram computing exact quantiles over recent observations."""

    def __init__(self, name: str, description: str = "", max_samples: int = 2048) -> None:
        if max_samples <= 0:
            raise ValueError("max_samples must be positive")
        self.name = name
        self.description = description
        self.max_samples = max_samples
        self._samples: dict[tuple[tuple[str, str], ...], list[float]] = {}
        self._lock = threading.Lock()

    def observe(self, value: float, labels: Mapping[str, str] | None = None) -> None:
        """Record a single observation."""
        key = _normalize_labels(labels)
        with self._lock:
            bucket = self._samples.setdefault(key, [])
            bucket.append(value)
            if len(bucket) > self.max_samples:
                del bucket[0]

    def stats(self, labels: Mapping[str, str] | None = None) -> HistogramStats | None:
        """Compute summary statistics for the given label set."""
        key = _normalize_labels(labels)
        with self._lock:
            values = sorted(self._samples.get(key, ()))
        if not values:
            return None
        count = len(values)
        total = sum(values)
        return HistogramStats(
            count=count,
            total=total,
            min_value=values[0],
            max_value=values[-1],
            mean=total / count,
            p50=values[int(0.50 * (count - 1))],
            p95=values[int(0.95 * (count - 1))],
            p99=values[int(0.99 * (count - 1))],
        )


class TelemetryRegistry:
    """Central registry for metrics and recently finished tracing spans."""

    def __init__(self, max_spans: int = 500) -> None:
        self._counters: dict[str, Counter] = {}
        self._gauges: dict[str, Gauge] = {}
        self._histograms: dict[str, Histogram] = {}
        self._spans: list[TraceSpan] = []
        self._max_spans = max_spans
        self._lock = threading.Lock()

    def counter(self, name: str, description: str = "") -> Counter:
        """Fetch or create a named counter."""
        with self._lock:
            if name not in self._counters:
                self._counters[name] = Counter(name, description)
            return self._counters[name]

    def gauge(self, name: str, description: str = "") -> Gauge:
        """Fetch or create a named gauge."""
        with self._lock:
            if name not in self._gauges:
                self._gauges[name] = Gauge(name, description)
            return self._gauges[name]

    def histogram(self, name: str, description: str = "") -> Histogram:
        """Fetch or create a named histogram."""
        with self._lock:
            if name not in self._histograms:
                self._histograms[name] = Histogram(name, description)
            return self._histograms[name]

    @contextmanager
    def span(
        self,
        name: str,
        *,
        parent: TraceSpan | None = None,
        tags: Mapping[str, Any] | None = None,
    ) -> Iterator[TraceSpan]:
        """Measure an operation inside a recorded TraceSpan."""
        active = TraceSpan(
            name=name,
            trace_id=parent.trace_id if parent is not None else uuid.uuid4().hex,
            parent_span_id=parent.span_id if parent is not None else None,
            tags=dict(tags) if tags else {},
        )
        try:
            yield active
        except BaseException as exc:
            active.finish(error=exc)
            raise
        else:
            active.finish()
        finally:
            with self._lock:
                self._spans.append(active)
                if len(self._spans) > self._max_spans:
                    del self._spans[0]

    def recent_spans(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return serialized copies of the most recent tracing spans."""
        with self._lock:
            return [s.to_dict() for s in self._spans[-limit:]]

    def export_prometheus_text(self) -> str:
        """Render counters and gauges in Prometheus exposition text format."""
        lines: list[str] = []
        with self._lock:
            counters = list(self._counters.values())
            gauges = list(self._gauges.values())
        for metric in counters:
            if metric.description:
                lines.append(f"# HELP {metric.name} {metric.description}")
            lines.append(f"# TYPE {metric.name} counter")
            for labels, value in metric.items():
                lines.append(f"{metric.name}{_format_labels(labels)} {value}")
        for metric in gauges:
            if metric.description:
                lines.append(f"# HELP {metric.name} {metric.description}")
            lines.append(f"# TYPE {metric.name} gauge")
            for labels, value in metric.items():
                lines.append(f"{metric.name}{_format_labels(labels)} {value}")
        return "\n".join(lines) + ("\n" if lines else "")
