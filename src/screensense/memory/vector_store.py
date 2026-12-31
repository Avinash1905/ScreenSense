"""Flat exact vector store supporting cosine, dot, and L2 search."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any, Literal

DistanceMetric = Literal["cosine", "dot", "euclidean"]
MetadataPredicate = Callable[[Mapping[str, Any]], bool]


@dataclass(frozen=True)
class VectorRecord:
    """Stored vector paired with its identifier and arbitrary metadata."""

    record_id: str
    vector: tuple[float, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.record_id.strip():
            raise ValueError("record_id must be non-empty")
        if not self.vector:
            raise ValueError("vector must not be empty")
        if not isinstance(self.vector, tuple):
            object.__setattr__(self, "vector", tuple(float(v) for v in self.vector))


@dataclass(frozen=True)
class VectorSearchHit:
    """Single nearest-neighbor hit returned by FlatVectorStore."""

    record_id: str
    score: float
    metadata: dict[str, Any]
    rank: int = 0


def _compute_score(a: Sequence[float], b: Sequence[float], metric: DistanceMetric) -> float:
    if metric == "dot":
        return sum(x * y for x, y in zip(a, b))
    if metric == "euclidean":
        dist = math.sqrt(sum((x - y) * (x - y) for x, y in zip(a, b)))
        return -dist
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    denom = math.sqrt(na) * math.sqrt(nb)
    return 0.0 if denom == 0.0 else dot / denom


class FlatVectorStore:
    """Exact linear-scan vector store optimized for small-to-medium timelines."""

    def __init__(self, dimensions: int, metric: DistanceMetric = "cosine") -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        if metric not in ("cosine", "dot", "euclidean"):
            raise ValueError(f"Unsupported metric: {metric}")
        self.dimensions = dimensions
        self.metric: DistanceMetric = metric
        self._records: dict[str, VectorRecord] = {}
        self._norms: dict[str, float] = {}

    def __len__(self) -> int:
        return len(self._records)

    def __contains__(self, record_id: object) -> bool:
        return record_id in self._records

    def _validate_vector(self, vector: Sequence[float]) -> tuple[float, ...]:
        if len(vector) != self.dimensions:
            raise ValueError(f"Expected vector of length {self.dimensions}, got {len(vector)}")
        vals = tuple(float(v) for v in vector)
        for v in vals:
            if not math.isfinite(v):
                raise ValueError("Vector elements must be finite numbers")
        return vals

    def upsert(
        self,
        record_id: str,
        vector: Sequence[float],
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        """Insert or replace a single vector record."""
        validated = self._validate_vector(vector)
        record = VectorRecord(
            record_id=record_id,
            vector=validated,
            metadata=dict(metadata or {}),
        )
        self._records[record_id] = record
        self._norms[record_id] = math.sqrt(sum(v * v for v in validated))

    def upsert_batch(self, items: Iterable[VectorRecord]) -> int:
        """Insert or replace multiple VectorRecord instances."""
        count = 0
        for item in items:
            self.upsert(item.record_id, item.vector, item.metadata)
            count += 1
        return count

    def get(self, record_id: str) -> VectorRecord | None:
        """Retrieve a stored record by id."""
        return self._records.get(record_id)

    def delete(self, record_id: str) -> bool:
        """Delete a stored record, returning True if it existed."""
        self._norms.pop(record_id, None)
        return self._records.pop(record_id, None) is not None

    def clear(self) -> None:
        """Remove all vectors from the store."""
        self._records.clear()
        self._norms.clear()

    def search(
        self,
        query_vector: Sequence[float],
        top_k: int = 10,
        predicate: MetadataPredicate | None = None,
        min_score: float | None = None,
    ) -> list[VectorSearchHit]:
        """Return top-k nearest neighbors ordered by descending score."""
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        query = self._validate_vector(query_vector)
        if not self._records:
            return []

        q_norm = math.sqrt(sum(v * v for v in query))
        scored: list[tuple[float, VectorRecord]] = []

        for record_id, record in self._records.items():
            if predicate is not None and not predicate(record.metadata):
                continue
            if self.metric == "cosine":
                denom = q_norm * self._norms[record_id]
                score = 0.0 if denom == 0.0 else sum(x * y for x, y in zip(query, record.vector)) / denom
            else:
                score = _compute_score(query, record.vector, self.metric)
            if min_score is not None and score < min_score:
                continue
            scored.append((score, record))

        scored.sort(key=lambda pair: (pair[0], pair[1].record_id), reverse=True)
        return [
            VectorSearchHit(
                record_id=rec.record_id,
                score=score,
                metadata=dict(rec.metadata),
                rank=idx + 1,
            )
            for idx, (score, rec) in enumerate(scored[:top_k])
        ]

    def to_snapshot(self) -> dict[str, Any]:
        """Serialize the entire vector store to a JSON-friendly dictionary."""
        return {
            "dimensions": self.dimensions,
            "metric": self.metric,
            "records": [
                {
                    "record_id": rec.record_id,
                    "vector": list(rec.vector),
                    "metadata": dict(rec.metadata),
                }
                for rec in self._records.values()
            ],
        }

    def save(self, path: str | Path) -> None:
        """Persist the store as JSON to the target path."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_snapshot()), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> FlatVectorStore:
        """Load a FlatVectorStore previously written by save()."""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        store = cls(dimensions=int(payload["dimensions"]), metric=payload.get("metric", "cosine"))
        for raw in payload.get("records", []):
            store.upsert(raw["record_id"], raw["vector"], raw.get("metadata"))
        return store

    def health_stats(self) -> dict[str, Any]:
        """Return diagnostic metrics about stored vectors."""
        zero_vectors = sum(1 for norm in self._norms.values() if norm == 0.0)
        avg_norm = (sum(self._norms.values()) / len(self._norms)) if self._norms else 0.0
        return {
            "count": len(self._records),
            "dimensions": self.dimensions,
            "metric": self.metric,
            "zero_vectors": zero_vectors,
            "average_norm": round(avg_norm, 6),
        }
