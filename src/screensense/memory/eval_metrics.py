"""Retrieval evaluation metrics: Recall@K, Precision@K, MRR, MAP, and NDCG@K."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import math


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def recall_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int) -> float:
    """Fraction of relevant items present in the top-k retrieved results."""
    if k <= 0:
        raise ValueError("k must be positive")
    rel_set = set(relevant)
    if not rel_set:
        return 0.0
    top_k = _dedupe_preserve_order(retrieved)[:k]
    hits = sum(1 for item in top_k if item in rel_set)
    return hits / len(rel_set)


def precision_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int) -> float:
    """Fraction of top-k retrieved items that are relevant."""
    if k <= 0:
        raise ValueError("k must be positive")
    rel_set = set(relevant)
    top_k = _dedupe_preserve_order(retrieved)[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for item in top_k if item in rel_set)
    return hits / k


def hit_rate_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int) -> float:
    """Returns 1.0 if at least one relevant item appears in top-k, else 0.0."""
    if k <= 0:
        raise ValueError("k must be positive")
    rel_set = set(relevant)
    if not rel_set:
        return 0.0
    top_k = _dedupe_preserve_order(retrieved)[:k]
    return 1.0 if any(item in rel_set for item in top_k) else 0.0


def reciprocal_rank(retrieved: Sequence[str], relevant: Iterable[str]) -> float:
    """Reciprocal rank (1/rank) of the first relevant result, or 0.0."""
    rel_set = set(relevant)
    if not rel_set:
        return 0.0
    for rank, item in enumerate(_dedupe_preserve_order(retrieved), start=1):
        if item in rel_set:
            return 1.0 / rank
    return 0.0


def average_precision(retrieved: Sequence[str], relevant: Iterable[str]) -> float:
    """Average Precision (AP) for a single ranked result list."""
    rel_set = set(relevant)
    if not rel_set:
        return 0.0
    hits = 0
    precision_sum = 0.0
    for rank, item in enumerate(_dedupe_preserve_order(retrieved), start=1):
        if item in rel_set:
            hits += 1
            precision_sum += hits / rank
    return precision_sum / len(rel_set)


def dcg_at_k(
    retrieved: Sequence[str],
    relevance_grades: Mapping[str, float],
    k: int,
) -> float:
    """Discounted Cumulative Gain at cutoff ``k`` using exponential gains."""
    if k <= 0:
        raise ValueError("k must be positive")
    score = 0.0
    for rank, item in enumerate(_dedupe_preserve_order(retrieved)[:k], start=1):
        rel = relevance_grades.get(item, 0.0)
        if rel > 0.0:
            score += (math.pow(2.0, rel) - 1.0) / math.log2(rank + 1.0)
    return score


def ndcg_at_k(
    retrieved: Sequence[str],
    relevance_grades: Mapping[str, float],
    k: int,
) -> float:
    """Normalized Discounted Cumulative Gain at cutoff ``k``."""
    if k <= 0:
        raise ValueError("k must be positive")
    ideal_gains = sorted((g for g in relevance_grades.values() if g > 0.0), reverse=True)[:k]
    idcg = sum(
        (math.pow(2.0, rel) - 1.0) / math.log2(rank + 1.0)
        for rank, rel in enumerate(ideal_gains, start=1)
    )
    if idcg == 0.0:
        return 0.0
    return dcg_at_k(retrieved, relevance_grades, k) / idcg


@dataclass(frozen=True)
class QueryJudgment:
    """Ground-truth relevance annotations paired with retrieved document IDs."""

    query_id: str
    retrieved_ids: tuple[str, ...]
    relevance_grades: dict[str, float]

    @property
    def relevant_ids(self) -> frozenset[str]:
        return frozenset(doc_id for doc_id, grade in self.relevance_grades.items() if grade > 0.0)

    @classmethod
    def binary(
        cls,
        query_id: str,
        retrieved_ids: Sequence[str],
        relevant_ids: Iterable[str],
    ) -> QueryJudgment:
        return cls(
            query_id=query_id,
            retrieved_ids=tuple(retrieved_ids),
            relevance_grades={doc_id: 1.0 for doc_id in relevant_ids},
        )


@dataclass(frozen=True)
class QueryMetricSummary:
    """Metric scores computed for a single evaluation query."""

    query_id: str
    mrr: float
    map_score: float
    recall: dict[int, float] = field(default_factory=dict)
    precision: dict[int, float] = field(default_factory=dict)
    hit_rate: dict[int, float] = field(default_factory=dict)
    ndcg: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregate benchmark report across multiple retrieval queries."""

    query_count: int
    mrr: float
    map_score: float
    recall_at_k: dict[int, float]
    precision_at_k: dict[int, float]
    hit_rate_at_k: dict[int, float]
    ndcg_at_k: dict[int, float]
    per_query: tuple[QueryMetricSummary, ...]

    def to_summary_dict(self) -> dict[str, object]:
        return {
            "query_count": self.query_count,
            "mrr": round(self.mrr, 4),
            "map": round(self.map_score, 4),
            "recall_at_k": {str(k): round(v, 4) for k, v in self.recall_at_k.items()},
            "precision_at_k": {str(k): round(v, 4) for k, v in self.precision_at_k.items()},
            "hit_rate_at_k": {str(k): round(v, 4) for k, v in self.hit_rate_at_k.items()},
            "ndcg_at_k": {str(k): round(v, 4) for k, v in self.ndcg_at_k.items()},
        }


def evaluate_retrieval(
    judgments: Sequence[QueryJudgment],
    cutoffs: Sequence[int] = (1, 3, 5, 10),
) -> EvaluationReport:
    """Evaluate a batch of query judgments across the requested K cutoffs."""
    sorted_k = sorted({int(k) for k in cutoffs if k > 0})
    if not sorted_k:
        raise ValueError("cutoffs must contain at least one positive integer")
    if not judgments:
        zeros = {k: 0.0 for k in sorted_k}
        return EvaluationReport(0, 0.0, 0.0, zeros, dict(zeros), dict(zeros), dict(zeros), ())

    per_query: list[QueryMetricSummary] = []
    for item in judgments:
        rel = item.relevant_ids
        per_query.append(
            QueryMetricSummary(
                query_id=item.query_id,
                mrr=reciprocal_rank(item.retrieved_ids, rel),
                map_score=average_precision(item.retrieved_ids, rel),
                recall={k: recall_at_k(item.retrieved_ids, rel, k) for k in sorted_k},
                precision={k: precision_at_k(item.retrieved_ids, rel, k) for k in sorted_k},
                hit_rate={k: hit_rate_at_k(item.retrieved_ids, rel, k) for k in sorted_k},
                ndcg={k: ndcg_at_k(item.retrieved_ids, item.relevance_grades, k) for k in sorted_k},
            )
        )

    n = len(per_query)
    return EvaluationReport(
        query_count=n,
        mrr=sum(q.mrr for q in per_query) / n,
        map_score=sum(q.map_score for q in per_query) / n,
        recall_at_k={k: sum(q.recall[k] for q in per_query) / n for k in sorted_k},
        precision_at_k={k: sum(q.precision[k] for q in per_query) / n for k in sorted_k},
        hit_rate_at_k={k: sum(q.hit_rate[k] for q in per_query) / n for k in sorted_k},
        ndcg_at_k={k: sum(q.ndcg[k] for q in per_query) / n for k in sorted_k},
        per_query=tuple(per_query),
    )
