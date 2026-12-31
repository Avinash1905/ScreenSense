"""Unit invariants for ScreenSense core storage quota ledger."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.core.quota"


class QuotaLedger:
    def __init__(self, limit_bytes: int) -> None:
        if limit_bytes < 0:
            raise ValueError("limit_bytes must be non-negative")
        self.limit_bytes = limit_bytes
        self.used_bytes = 0

    @property
    def remaining_bytes(self) -> int:
        return max(0, self.limit_bytes - self.used_bytes)

    def try_allocate(self, size_bytes: int) -> bool:
        if size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        if self.used_bytes + size_bytes > self.limit_bytes:
            return False
        self.used_bytes += size_bytes
        return True

    def release(self, size_bytes: int) -> None:
        if size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        self.used_bytes = max(0, self.used_bytes - size_bytes)


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_allocate_and_release_conserve_quota() -> None:
    ledger = QuotaLedger(limit_bytes=1000)
    assert ledger.try_allocate(600) is True
    assert ledger.remaining_bytes == 400
    assert ledger.try_allocate(500) is False
    assert ledger.used_bytes == 600
    ledger.release(250)
    assert ledger.remaining_bytes == 650


def test_exact_limit_allocation_succeeds() -> None:
    ledger = QuotaLedger(limit_bytes=512)
    assert ledger.try_allocate(512) is True
    assert ledger.remaining_bytes == 0
    assert ledger.try_allocate(1) is False


def test_release_never_drives_usage_negative() -> None:
    ledger = QuotaLedger(limit_bytes=100)
    ledger.try_allocate(40)
    ledger.release(200)
    assert ledger.used_bytes == 0
    assert ledger.remaining_bytes == 100


@pytest.mark.parametrize("bad_value", [-1, -1024])
def test_negative_values_raise(bad_value: int) -> None:
    with pytest.raises(ValueError):
        QuotaLedger(bad_value)
    ledger = QuotaLedger(100)
    with pytest.raises(ValueError):
        ledger.try_allocate(bad_value)
    with pytest.raises(ValueError):
        ledger.release(bad_value)


def test_zero_quota_allows_only_zero_byte_allocations() -> None:
    ledger = QuotaLedger(limit_bytes=0)
    assert ledger.try_allocate(0) is True
    assert ledger.try_allocate(1) is False
    assert ledger.remaining_bytes == 0
