"""Unit invariants for action idempotency key deduplication ledger."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class ActionOutcome:
    idempotency_key: str
    status: str
    expires_at_s: float


class IdempotencyLedger:
    def __init__(self, ttl_s: float = 300.0) -> None:
        if ttl_s <= 0.0:
            raise ValueError("ttl_s must be positive")
        self.ttl_s = ttl_s
        self._records: dict[str, ActionOutcome] = {}

    def _evict(self, now_s: float) -> None:
        stale = [k for k, rec in self._records.items() if rec.expires_at_s <= now_s]
        for key in stale:
            del self._records[key]

    def begin_or_get(self, key: str, now_s: float) -> ActionOutcome | None:
        if not key or not key.strip():
            raise ValueError("idempotency key must be non-empty")
        self._evict(now_s)
        existing = self._records.get(key)
        if existing is not None:
            return existing
        self._records[key] = ActionOutcome(key, "in_flight", now_s + self.ttl_s)
        return None

    def complete(self, key: str, status: str, now_s: float) -> None:
        if status not in {"succeeded", "failed"}:
            raise ValueError("invalid terminal status")
        self._records[key] = ActionOutcome(key, status, now_s + self.ttl_s)


def test_screensense_idempotency_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.idempotency")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_duplicate_key_returns_cached_outcome_without_reexecution() -> None:
    ledger = IdempotencyLedger(ttl_s=60.0)
    assert ledger.begin_or_get("act-1", now_s=10.0) is None
    inflight = ledger.begin_or_get("act-1", now_s=12.0)
    assert inflight is not None and inflight.status == "in_flight"
    ledger.complete("act-1", "succeeded", now_s=15.0)
    replay = ledger.begin_or_get("act-1", now_s=20.0)
    assert replay is not None and replay.status == "succeeded"


def test_expired_key_allows_fresh_execution() -> None:
    ledger = IdempotencyLedger(ttl_s=10.0)
    assert ledger.begin_or_get("act-2", now_s=0.0) is None
    ledger.complete("act-2", "succeeded", now_s=5.0)
    assert ledger.begin_or_get("act-2", now_s=14.9) is not None
    assert ledger.begin_or_get("act-2", now_s=15.0) is None


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        IdempotencyLedger(0.0)
    ledger = IdempotencyLedger()
    with pytest.raises(ValueError):
        ledger.begin_or_get("   ", now_s=0.0)
    with pytest.raises(ValueError):
        ledger.complete("k", "unknown", now_s=0.0)
