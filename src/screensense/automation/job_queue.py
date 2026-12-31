"""Priority async job queue with delayed execution, retries, and dead-letter queue."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import Enum
import heapq
import inspect
import random
import time
from typing import Any
import uuid


class JobStatus(str, Enum):
    """Lifecycle status of a scheduled job."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    RETRYING = "retrying"
    DEAD_LETTER = "dead_letter"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class RetryPolicy:
    """Exponential backoff retry configuration with optional jitter."""

    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 30.0
    jitter_ratio: float = 0.1

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_delay_seconds < 0:
            raise ValueError("base_delay_seconds must be non-negative")
        if self.max_delay_seconds < self.base_delay_seconds:
            raise ValueError("max_delay_seconds must be >= base_delay_seconds")

    def compute_delay(self, attempt: int) -> float:
        """Compute delay before the next retry after failed ``attempt``."""
        raw = min(self.max_delay_seconds, self.base_delay_seconds * (2 ** max(0, attempt - 1)))
        if self.jitter_ratio > 0 and raw > 0:
            spread = raw * self.jitter_ratio
            raw = max(0.0, raw + random.uniform(-spread, spread))
        return raw


@dataclass
class JobRecord:
    """Mutable tracking state for an enqueued job."""

    job_id: str
    task_name: str
    payload: dict[str, Any]
    priority: int
    retry_policy: RetryPolicy
    scheduled_at: float
    status: JobStatus = JobStatus.QUEUED
    attempts: int = 0
    result: Any = None
    last_error: str = ""
    history: list[str] = field(default_factory=list)


JobHandler = Callable[[dict[str, Any]], Any | Awaitable[Any]]


class AsyncJobQueue:
    """In-memory heap-backed async job scheduler with DLQ support."""

    def __init__(self, default_retry: RetryPolicy | None = None) -> None:
        self.default_retry = default_retry or RetryPolicy()
        self._handlers: dict[str, JobHandler] = {}
        self._jobs: dict[str, JobRecord] = {}
        self._heap: list[tuple[float, int, int, str]] = []
        self._dead_letters: list[JobRecord] = []
        self._seq = 0
        self._cancelled: set[str] = set()

    def register_handler(self, task_name: str, handler: JobHandler) -> None:
        """Register a sync or async callable for ``task_name``."""
        if not task_name.strip():
            raise ValueError("task_name must be non-empty")
        self._handlers[task_name] = handler

    def enqueue(
        self,
        task_name: str,
        payload: dict[str, Any] | None = None,
        *,
        priority: int = 100,
        delay_seconds: float = 0.0,
        retry_policy: RetryPolicy | None = None,
        job_id: str | None = None,
    ) -> JobRecord:
        """Schedule a job for immediate or delayed execution."""
        if delay_seconds < 0:
            raise ValueError("delay_seconds must be non-negative")
        jid = job_id or f"job_{uuid.uuid4().hex[:12]}"
        if jid in self._jobs:
            raise ValueError(f"Duplicate job_id: {jid}")
        run_at = time.monotonic() + delay_seconds
        record = JobRecord(
            job_id=jid,
            task_name=task_name,
            payload=dict(payload or {}),
            priority=priority,
            retry_policy=retry_policy or self.default_retry,
            scheduled_at=run_at,
        )
        self._jobs[jid] = record
        self._seq += 1
        heapq.heappush(self._heap, (run_at, priority, self._seq, jid))
        return record

    def cancel(self, job_id: str) -> bool:
        """Cancel a queued or retrying job before it executes."""
        record = self._jobs.get(job_id)
        if record is None or record.status not in (JobStatus.QUEUED, JobStatus.RETRYING):
            return False
        record.status = JobStatus.CANCELLED
        self._cancelled.add(job_id)
        return True

    def get_job(self, job_id: str) -> JobRecord | None:
        return self._jobs.get(job_id)

    @property
    def dead_letters(self) -> tuple[JobRecord, ...]:
        return tuple(self._dead_letters)

    @property
    def pending_count(self) -> int:
        return sum(
            1 for job in self._jobs.values() if job.status in (JobStatus.QUEUED, JobStatus.RETRYING)
        )

    async def _invoke(self, handler: JobHandler, payload: dict[str, Any]) -> Any:
        outcome = handler(payload)
        if inspect.isawaitable(outcome):
            return await outcome
        return outcome

    async def run_next(self, wait: bool = False) -> JobRecord | None:
        """Pop and run the next ready job, retrying on failure or moving to DLQ."""
        while self._heap:
            run_at, _prio, _seq, jid = self._heap[0]
            if jid in self._cancelled:
                heapq.heappop(self._heap)
                self._cancelled.discard(jid)
                continue
            now = time.monotonic()
            if run_at > now:
                if not wait:
                    return None
                await asyncio.sleep(run_at - now)
                continue

            heapq.heappop(self._heap)
            record = self._jobs[jid]
            handler = self._handlers.get(record.task_name)
            record.status = JobStatus.RUNNING
            record.attempts += 1

            try:
                if handler is None:
                    raise KeyError(f"No handler registered for task '{record.task_name}'")
                record.result = await self._invoke(handler, dict(record.payload))
                record.status = JobStatus.SUCCEEDED
                record.history.append(f"attempt {record.attempts}: succeeded")
                return record
            except Exception as exc:
                record.last_error = str(exc)
                record.history.append(f"attempt {record.attempts}: {exc}")
                if record.attempts < record.retry_policy.max_attempts:
                    delay = record.retry_policy.compute_delay(record.attempts)
                    record.status = JobStatus.RETRYING
                    record.scheduled_at = time.monotonic() + delay
                    self._seq += 1
                    heapq.heappush(
                        self._heap,
                        (record.scheduled_at, record.priority, self._seq, record.job_id),
                    )
                else:
                    record.status = JobStatus.DEAD_LETTER
                    self._dead_letters.append(record)
                return record
        return None

    async def drain(self, concurrency: int = 1) -> list[JobRecord]:
        """Process all scheduled jobs (including retries) until queue is empty."""
        if concurrency < 1:
            raise ValueError("concurrency must be >= 1")
        completed: list[JobRecord] = []

        async def _worker() -> None:
            while self.pending_count > 0:
                job = await self.run_next(wait=True)
                if job is None:
                    await asyncio.sleep(0.01)
                    continue
                if job.status in (JobStatus.SUCCEEDED, JobStatus.DEAD_LETTER):
                    completed.append(job)

        await asyncio.gather(*(_worker() for _ in range(concurrency)))
        return completed
