"""Hybrid lexical + semantic timeline retriever using Reciprocal Rank Fusion."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import math

from .base import (
    BaseMemoryStore,
    MemoryEntry,
    MemoryQuery,
    MemorySearchResult,
    MemoryStats,
)
from .bm25 import BM25Index
from .embeddings import EmbeddingProvider, HashingEmbeddingProvider
from .vector_store import FlatVectorStore


@dataclass(frozen=True)
class HybridConfig:
    """Tuning parameters for hybrid RRF timeline retrieval."""

    rrf_k: int = 60
    bm25_weight: float = 1.0
    vector_weight: float = 1.0
    candidate_multiplier: int = 4
    recency_half_life_hours: float | None = 168.0
    recency_boost: float = 0.15

    def __post_init__(self) -> None:
        if self.rrf_k <= 0:
            raise ValueError("rrf_k must be positive")
        if self.bm25_weight < 0.0 or self.vector_weight < 0.0:
            raise ValueError("fusion weights must be non-negative")
        if self.bm25_weight == 0.0 and self.vector_weight == 0.0:
            raise ValueError("at least one of bm25_weight or vector_weight must be > 0")
        if self.candidate_multiplier < 1:
            raise ValueError("candidate_multiplier must be >= 1")


def reciprocal_rank_fusion(
    ranked_lists: Sequence[tuple[str, float, Sequence[str]]],
    rrf_k: int = 60,
) -> list[tuple[str, float, dict[str, int]]]:
    """Fuse multiple ranked identifier lists using weighted RRF.

    Each tuple in ``ranked_lists`` contains ``(source_name, weight, doc_ids)``.
    Returns ``[(doc_id, fused_score, {source_name: rank}), ...]`` sorted by score.
    """
    scores: dict[str, float] = defaultdict(float)
    ranks: dict[str, dict[str, int]] = defaultdict(dict)

    for source_name, weight, doc_ids in ranked_lists:
        if weight <= 0.0:
            continue
        seen: set[str] = set()
        for idx, doc_id in enumerate(doc_ids, start=1):
            if doc_id in seen:
                continue
            seen.add(doc_id)
            scores[doc_id] += weight / (rrf_k + idx)
            ranks[doc_id][source_name] = idx

    fused = [(doc_id, score, ranks[doc_id]) for doc_id, score in scores.items()]
    fused.sort(key=lambda item: (item[1], item[0]), reverse=True)
    return fused


def _recency_multiplier(
    captured_at: datetime,
    now: datetime,
    half_life_hours: float | None,
    boost: float,
) -> float:
    if half_life_hours is None or half_life_hours <= 0.0 or boost <= 0.0:
        return 1.0
    age_hours = max(0.0, (now - captured_at).total_seconds() / 3600.0)
    decay = math.exp(-math.log(2.0) * age_hours / half_life_hours)
    return 1.0 + boost * decay


class HybridTimelineRetriever(BaseMemoryStore):
    """Unified timeline store pairing BM25Index with FlatVectorStore via RRF."""

    def __init__(
        self,
        embedder: EmbeddingProvider | None = None,
        config: HybridConfig | None = None,
        bm25_index: BM25Index | None = None,
    ) -> None:
        self.embedder: EmbeddingProvider = embedder or HashingEmbeddingProvider()
        self.config = config or HybridConfig()
        self.bm25 = bm25_index or BM25Index()
        self.vectors = FlatVectorStore(dimensions=self.embedder.dimensions, metric="cosine")
        self._entries: dict[str, MemoryEntry] = {}

    def _entry_document(self, entry: MemoryEntry) -> str:
        parts = [entry.app_name, entry.window_title, entry.url, " ".join(entry.tags), entry.text]
        return " ".join(p for p in parts if p).strip()

    def add(self, entry: MemoryEntry) -> None:
        self._entries[entry.entry_id] = entry
        doc_text = self._entry_document(entry)
        meta = {
            "frame_id": entry.frame_id,
            "app_name": entry.app_name,
            "captured_at": entry.captured_at.isoformat(),
            "tags": list(entry.tags),
        }
        self.bm25.add(entry.entry_id, doc_text, meta)
        embedding = self.embedder.embed(doc_text)
        self.vectors.upsert(entry.entry_id, embedding, meta)

    def get(self, entry_id: str) -> MemoryEntry | None:
        return self._entries.get(entry_id)

    def delete(self, entry_id: str) -> bool:
        existed = self._entries.pop(entry_id, None) is not None
        self.bm25.delete(entry_id)
        self.vectors.delete(entry_id)
        return existed

    def search(
        self,
        query: MemoryQuery,
        reference_time: datetime | None = None,
    ) -> list[MemorySearchResult]:
        if not self._entries:
            return []

        now = reference_time or datetime.now(tz=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        if not query.text.strip():
            filtered = [
                e for e in self._entries.values() if self.matches_basic_filters(e, query)
            ]
            filtered.sort(key=lambda e: e.captured_at, reverse=True)
            return [
                MemorySearchResult(entry=entry, score=1.0, rank=idx + 1, source="hybrid:recent")
                for idx, entry in enumerate(filtered[: query.top_k])
            ]

        pool = max(query.top_k * self.config.candidate_multiplier, query.top_k)
        bm25_hits = self.bm25.search(query.text, top_k=pool)
        bm25_ids = [
            hit.doc_id
            for hit in bm25_hits
            if hit.doc_id in self._entries
            and self.matches_basic_filters(self._entries[hit.doc_id], query)
        ]

        query_vec = self.embedder.embed(query.text)
        vec_hits = self.vectors.search(
            query_vec,
            top_k=pool,
            predicate=lambda meta: self._matches_id_filter(meta.get("frame_id"), query),
        )
        vec_ids = [
            hit.record_id
            for hit in vec_hits
            if hit.record_id in self._entries
            and self.matches_basic_filters(self._entries[hit.record_id], query)
        ]

        fused = reciprocal_rank_fusion(
            [
                ("bm25", self.config.bm25_weight, bm25_ids),
                ("vector", self.config.vector_weight, vec_ids),
            ],
            rrf_k=self.config.rrf_k,
        )

        reranked: list[tuple[float, MemoryEntry, dict[str, int]]] = []
        for entry_id, base_score, source_ranks in fused:
            entry = self._entries[entry_id]
            boost = _recency_multiplier(
                entry.captured_at,
                now,
                self.config.recency_half_life_hours,
                self.config.recency_boost,
            )
            score = base_score * boost
            if score >= query.min_score:
                reranked.append((score, entry, source_ranks))

        reranked.sort(key=lambda item: (item[0], item[1].captured_at), reverse=True)
        return [
            MemorySearchResult(
                entry=entry,
                score=round(score, 6),
                rank=idx + 1,
                source="hybrid:" + "+".join(sorted(source_ranks.keys())),
            )
            for idx, (score, entry, source_ranks) in enumerate(reranked[: query.top_k])
        ]

    @staticmethod
    def _matches_id_filter(frame_id: object, query: MemoryQuery) -> bool:
        del query
        return frame_id is not None

    def stats(self) -> MemoryStats:
        if not self._entries:
            return MemoryStats(0, 0, 0, None, None)
        entries = list(self._entries.values())
        timestamps = [e.captured_at for e in entries]
        return MemoryStats(
            entry_count=len(entries),
            unique_frames=len({e.frame_id for e in entries}),
            total_chars=sum(len(e.text) for e in entries),
            earliest_at=min(timestamps),
            latest_at=max(timestamps),
        )
