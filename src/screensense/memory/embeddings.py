"""Deterministic feature-hashing embedding providers using pure stdlib."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
import hashlib
import math
import re
from typing import Protocol, runtime_checkable

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def l2_normalize(vector: list[float]) -> list[float]:
    """Return an L2-normalized copy of vector (zero vector stays zero)."""
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return [0.0 for _ in vector]
    inv = 1.0 / norm
    return [v * inv for v in vector]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector dimensions must match: {len(a)} != {len(b)}")
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom == 0.0:
        return 0.0
    return dot / denom


def _signed_hash(feature: str, seed: int, dims: int) -> tuple[int, float]:
    """Hash a feature string to a bucket index and Rademacher sign."""
    digest = hashlib.blake2b(f"{seed}:{feature}".encode("utf-8"), digest_size=8).digest()
    raw = int.from_bytes(digest, "little", signed=False)
    bucket = raw % dims
    sign = 1.0 if ((raw >> 63) & 1) == 0 else -1.0
    return bucket, sign


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol implemented by text embedding backends."""

    @property
    def dimensions(self) -> int: ...

    def embed(self, text: str) -> list[float]: ...

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class HashingConfig:
    """Hyperparameters for the feature-hashing embedding provider."""

    dimensions: int = 256
    seed: int = 42
    token_weight: float = 1.0
    bigram_weight: float = 0.65
    char_ngram_size: int = 3
    char_ngram_weight: float = 0.35
    sublinear_tf: bool = True

    def __post_init__(self) -> None:
        if self.dimensions <= 0:
            raise ValueError("dimensions must be positive")
        if self.char_ngram_size < 0:
            raise ValueError("char_ngram_size must be non-negative")


class HashingEmbeddingProvider:
    """Maps arbitrary text into dense L2-normalized vectors via hashing trick."""

    def __init__(self, config: HashingConfig | None = None) -> None:
        self.config = config or HashingConfig()

    @property
    def dimensions(self) -> int:
        return self.config.dimensions

    def _extract_features(self, text: str) -> dict[str, float]:
        tokens = _TOKEN_RE.findall(text.lower())
        counts: dict[str, float] = {}
        cfg = self.config

        for token in tokens:
            key = f"w:{token}"
            counts[key] = counts.get(key, 0.0) + 1.0

        if cfg.bigram_weight > 0.0 and len(tokens) >= 2:
            for left, right in zip(tokens, tokens[1:]):
                key = f"b:{left}_{right}"
                counts[key] = counts.get(key, 0.0) + 1.0

        if cfg.char_ngram_size > 0 and cfg.char_ngram_weight > 0.0:
            n = cfg.char_ngram_size
            for token in tokens:
                padded = f"<{token}>"
                if len(padded) < n:
                    continue
                for idx in range(len(padded) - n + 1):
                    key = f"c:{padded[idx : idx + n]}"
                    counts[key] = counts.get(key, 0.0) + 1.0

        weighted: dict[str, float] = {}
        for key, raw_count in counts.items():
            tf = 1.0 + math.log(raw_count) if cfg.sublinear_tf else raw_count
            if key.startswith("w:"):
                weighted[key] = tf * cfg.token_weight
            elif key.startswith("b:"):
                weighted[key] = tf * cfg.bigram_weight
            else:
                weighted[key] = tf * cfg.char_ngram_weight
        return weighted

    def embed(self, text: str) -> list[float]:
        """Compute a deterministic embedding vector for the input text."""
        dims = self.config.dimensions
        vec = [0.0] * dims
        if not text or not text.strip():
            return vec

        features = self._extract_features(text)
        for feature, weight in features.items():
            bucket, sign = _signed_hash(feature, self.config.seed, dims)
            vec[bucket] += sign * weight
        return l2_normalize(vec)

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a sequence of texts preserving input order."""
        return [self.embed(item) for item in texts]


class CachedEmbeddingProvider:
    """LRU cache decorator around any EmbeddingProvider."""

    def __init__(self, backend: EmbeddingProvider, max_size: int = 2048) -> None:
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        self._backend = backend
        self._max_size = max_size
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    @property
    def dimensions(self) -> int:
        return self._backend.dimensions

    def embed(self, text: str) -> list[float]:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            self.hits += 1
            return list(cached)
        self.misses += 1
        vec = self._backend.embed(text)
        self._cache[key] = list(vec)
        if len(self._cache) > self._max_size:
            self._cache.popitem(last=False)
        return vec

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed(item) for item in texts]

    def clear_cache(self) -> None:
        """Drop all cached embeddings and reset hit/miss counters."""
        self._cache.clear()
        self.hits = 0
        self.misses = 0
