"""LRU/TTL cache and content hashing utilities for ScreenSense."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


def compute_sha256(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_blake2b(data: bytes, *, digest_size: int = 16) -> str:
    """Return lowercase hexadecimal BLAKE2b digest of raw bytes."""
    if not (1 <= digest_size <= 64):
        raise ValueError("digest_size must be between 1 and 64")
    return hashlib.blake2b(data, digest_size=digest_size).hexdigest()


def hash_json(payload: Any) -> str:
    """Compute a deterministic SHA-256 digest for a JSON-serializable object."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return compute_sha256(encoded)


@dataclass(slots=True)
class _CacheEntry(Generic[V]):
    """Internal entry holding cached value and optional expiry timestamp."""

    value: V
    expires_at: float | None


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Snapshot of LRU/TTL cache performance counters."""

    size: int
    max_size: int
    hits: int
    misses: int
    evictions: int
    expirations: int

    @property
    def hit_rate(self) -> float:
        """Fraction of lookups served from cache."""
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0


class LRUTTLCache(Generic[K, V]):
    """Thread-safe bounded LRU cache with optional per-entry TTL expiration."""

    def __init__(
        self,
        max_size: int = 256,
        *,
        default_ttl_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        if default_ttl_s is not None and default_ttl_s <= 0.0:
            raise ValueError("default_ttl_s must be positive when set")
        self.max_size = max_size
        self.default_ttl_s = default_ttl_s
        self._clock = clock
        self._entries: OrderedDict[K, _CacheEntry[V]] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0
        self._lock = threading.RLock()

    def _is_expired(self, entry: _CacheEntry[V], now: float) -> bool:
        return entry.expires_at is not None and now >= entry.expires_at

    def get(self, key: K, default: V | None = None) -> V | None:
        """Retrieve a value if present and unexpired, refreshing LRU position."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._misses += 1
                return default
            if self._is_expired(entry, self._clock()):
                del self._entries[key]
                self._expirations += 1
                self._misses += 1
                return default
            self._entries.move_to_end(key)
            self._hits += 1
            return entry.value

    def set(self, key: K, value: V, *, ttl_s: float | None = None) -> None:
        """Store a value with optional per-key TTL override."""
        effective_ttl = self.default_ttl_s if ttl_s is None else ttl_s
        if effective_ttl is not None and effective_ttl <= 0.0:
            raise ValueError("ttl_s must be positive when set")
        expires_at = None if effective_ttl is None else self._clock() + effective_ttl
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = _CacheEntry(value=value, expires_at=expires_at)
            while len(self._entries) > self.max_size:
                self._entries.popitem(last=False)
                self._evictions += 1

    def delete(self, key: K) -> bool:
        """Delete a key if present and return whether it existed."""
        with self._lock:
            return self._entries.pop(key, None) is not None

    def purge_expired(self) -> int:
        """Remove all expired entries and return the number purged."""
        now = self._clock()
        with self._lock:
            expired_keys = [k for k, v in self._entries.items() if self._is_expired(v, now)]
            for key in expired_keys:
                del self._entries[key]
            self._expirations += len(expired_keys)
            return len(expired_keys)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        with self._lock:
            self._entries.clear()

    def stats(self) -> CacheStats:
        """Return a snapshot of current cache metrics."""
        with self._lock:
            return CacheStats(
                size=len(self._entries),
                max_size=self.max_size,
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
                expirations=self._expirations,
            )

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


class ContentAddressableStore:
    """In-memory deduplicating blob store keyed by SHA-256 content digest."""

    def __init__(self, *, max_bytes: int = 128 * 1024 * 1024) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._blobs: dict[str, bytes] = {}
        self._refs: dict[str, int] = {}
        self._total_bytes = 0
        self._lock = threading.RLock()

    def put(self, data: bytes) -> str:
        """Store raw bytes, deduplicating identical payloads, and return the digest."""
        digest = compute_sha256(data)
        with self._lock:
            if digest in self._blobs:
                self._refs[digest] += 1
                return digest
            if self._total_bytes + len(data) > self.max_bytes:
                raise MemoryError("ContentAddressableStore capacity exceeded")
            self._blobs[digest] = data
            self._refs[digest] = 1
            self._total_bytes += len(data)
            return digest

    def get(self, digest: str) -> bytes | None:
        """Retrieve a stored payload by digest."""
        with self._lock:
            return self._blobs.get(digest)

    def release(self, digest: str) -> bool:
        """Decrement refcount and delete the blob when no references remain."""
        with self._lock:
            count = self._refs.get(digest)
            if count is None:
                return False
            if count <= 1:
                removed = self._blobs.pop(digest)
                del self._refs[digest]
                self._total_bytes -= len(removed)
                return True
            self._refs[digest] = count - 1
            return False

    @property
    def total_bytes(self) -> int:
        """Total unique bytes currently stored."""
        with self._lock:
            return self._total_bytes
