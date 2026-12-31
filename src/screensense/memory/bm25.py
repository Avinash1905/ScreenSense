"""Okapi BM25 inverted index for ScreenSense OCR snippets."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import math
import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]+")

DEFAULT_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "with",
    }
)


def _simple_stem(token: str) -> str:
    """Apply conservative suffix stripping for improved recall."""
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


@dataclass(frozen=True)
class BM25Hit:
    """Single document match produced by BM25Index."""

    doc_id: str
    score: float
    matched_terms: tuple[str, ...]
    rank: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class _IndexedDoc:
    doc_id: str
    raw_text: str
    lower_text: str
    length: int
    term_counts: Counter[str]
    metadata: dict[str, Any]


class BM25Index:
    """Incremental Okapi BM25 inverted index over text documents."""

    def __init__(
        self,
        k1: float = 1.5,
        b: float = 0.75,
        stopwords: Iterable[str] | None = DEFAULT_STOPWORDS,
        use_stemming: bool = True,
        phrase_boost: float = 0.25,
    ) -> None:
        if k1 < 0:
            raise ValueError("k1 must be non-negative")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must be between 0.0 and 1.0")
        self.k1 = k1
        self.b = b
        self.stopwords = frozenset(w.lower() for w in stopwords) if stopwords else frozenset()
        self.use_stemming = use_stemming
        self.phrase_boost = phrase_boost

        self._docs: dict[str, _IndexedDoc] = {}
        self._postings: dict[str, dict[str, int]] = defaultdict(dict)
        self._total_length = 0

    def __len__(self) -> int:
        return len(self._docs)

    @property
    def avg_doc_length(self) -> float:
        if not self._docs:
            return 0.0
        return self._total_length / len(self._docs)

    def tokenize(self, text: str) -> list[str]:
        """Tokenize, lowercase, drop stopwords, and optionally stem text."""
        tokens: list[str] = []
        for match in _TOKEN_RE.findall(text.lower()):
            if match in self.stopwords:
                continue
            tokens.append(_simple_stem(match) if self.use_stemming else match)
        return tokens

    def add(self, doc_id: str, text: str, metadata: Mapping[str, Any] | None = None) -> None:
        """Index or replace a document."""
        if not doc_id.strip():
            raise ValueError("doc_id must be non-empty")
        if doc_id in self._docs:
            self.delete(doc_id)
        tokens = self.tokenize(text)
        term_counts = Counter(tokens)
        doc = _IndexedDoc(
            doc_id=doc_id,
            raw_text=text,
            lower_text=text.lower(),
            length=len(tokens),
            term_counts=term_counts,
            metadata=dict(metadata or {}),
        )
        self._docs[doc_id] = doc
        self._total_length += doc.length
        for term, freq in term_counts.items():
            self._postings[term][doc_id] = freq

    def delete(self, doc_id: str) -> bool:
        """Remove a document and clean up empty posting lists."""
        doc = self._docs.pop(doc_id, None)
        if doc is None:
            return False
        self._total_length -= doc.length
        for term in doc.term_counts:
            posting = self._postings.get(term)
            if posting is not None:
                posting.pop(doc_id, None)
                if not posting:
                    del self._postings[term]
        return True

    def idf(self, term: str) -> float:
        """Compute Lucene-style smoothed inverse document frequency."""
        n_docs = len(self._docs)
        df = len(self._postings.get(term, ()))
        if n_docs == 0 or df == 0:
            return 0.0
        return math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

    def search(
        self,
        query: str,
        top_k: int = 10,
        min_score: float = 0.0,
    ) -> list[BM25Hit]:
        """Rank documents against the query string using Okapi BM25."""
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        query_terms = list(dict.fromkeys(self.tokenize(query)))
        if not query_terms or not self._docs:
            return []

        avgdl = self.avg_doc_length or 1.0
        scores: dict[str, float] = defaultdict(float)
        matched: dict[str, list[str]] = defaultdict(list)

        for term in query_terms:
            posting = self._postings.get(term)
            if not posting:
                continue
            term_idf = self.idf(term)
            for doc_id, tf in posting.items():
                doc = self._docs[doc_id]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (doc.length / avgdl))
                contrib = term_idf * (tf * (self.k1 + 1.0)) / denom
                scores[doc_id] += contrib
                matched[doc_id].append(term)

        phrase = query.strip().lower()
        if self.phrase_boost > 0.0 and " " in phrase:
            for doc_id in list(scores):
                if phrase in self._docs[doc_id].lower_text:
                    scores[doc_id] *= 1.0 + self.phrase_boost

        ranked = [
            (score, doc_id)
            for doc_id, score in scores.items()
            if score >= min_score and score > 0.0
        ]
        ranked.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
        return [
            BM25Hit(
                doc_id=doc_id,
                score=score,
                matched_terms=tuple(matched[doc_id]),
                rank=idx + 1,
                metadata=dict(self._docs[doc_id].metadata),
            )
            for idx, (score, doc_id) in enumerate(ranked[:top_k])
        ]

    def stats(self) -> dict[str, Any]:
        """Return index size and vocabulary diagnostics."""
        return {
            "documents": len(self._docs),
            "vocabulary_size": len(self._postings),
            "total_tokens": self._total_length,
            "avg_doc_length": round(self.avg_doc_length, 3),
            "k1": self.k1,
            "b": self.b,
        }
