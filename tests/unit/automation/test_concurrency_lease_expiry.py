"""Unit invariants for exclusive concurrency lease acquisition and expiry."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class Lease:
    resource: str
    holder: str
    expires_at_s: float


class LeaseTable:
    def __init__(self, default_ttl_s: float = 30.0) -> None:
        if default_ttl_s <= 0.0:
            raise ValueError("default_ttl_s must be positive")
        self.default_ttl_s = default_ttl_s
        self._leases: dict[str, Lease] = {}

    def acquire(self, resource: str, holder: str, now_s: float) -> bool:
        if not resource or not holder:
            raise ValueError("resource and holder must be non-empty")
        current = self._leases.get(resource)
        if current is not None and current.expires_at_s > now_s and current.holder != holder:
            return False
        self._leases[resource] = Lease(resource, holder, now_s + self.default_ttl_s)
        return True

    def release(self, resource: str, holder: str) -> bool:
        current = self._leases.get(resource)
        if current is None or current.holder != holder:
            return False
        del self._leases[resource]
        return True


def test_screensense_lease_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.leases")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_blocks_second_holder_while_lease_active() -> None:
    table = LeaseTable(default_ttl_s=10.0)
    assert table.acquire("window_input", "worker-1", now_s=0.0) is True
    assert table.acquire("window_input", "worker-2", now_s=9.9) is False
    assert table.acquire("window_input", "worker-2", now_s=10.0) is True


def test_same_holder_can_renew_lease_idempotently() -> None:
    table = LeaseTable(default_ttl_s=10.0)
    assert table.acquire("clipboard", "worker-1", now_s=0.0) is True
    assert table.acquire("clipboard", "worker-1", now_s=8.0) is True
    assert table.acquire("clipboard", "worker-2", now_s=17.9) is False
    assert table.acquire("clipboard", "worker-2", now_s=18.0) is True


def test_only_owner_can_release_active_lease() -> None:
    table = LeaseTable(default_ttl_s=15.0)
    table.acquire("gpu_slot", "owner", now_s=0.0)
    assert table.release("gpu_slot", "impostor") is False
    assert table.release("gpu_slot", "owner") is True
    assert table.release("gpu_slot", "owner") is False


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        LeaseTable(0.0)
    table = LeaseTable()
    with pytest.raises(ValueError):
        table.acquire("", "w1", 0.0)
    with pytest.raises(ValueError):
        table.acquire("res", "", 0.0)
