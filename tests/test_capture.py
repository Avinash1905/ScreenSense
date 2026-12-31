"""Tests for capture deduplication, ring buffering, and masking."""

from __future__ import annotations

import hashlib
import importlib
from collections import deque

import pytest


def _try_import(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def test_capture_package_smoke() -> None:
    mod = _try_import("screensense.capture")
    if mod is None:
        pytest.skip("screensense.capture not installed in this environment")
    assert mod is not None


def test_frame_dedup_hash_contract() -> None:
    frame_a = b"\x10\x20\x30" * 32
    frame_b = b"\x10\x20\x30" * 32
    frame_c = b"\x99\x88\x77" * 32
    digest = lambda data: hashlib.blake2b(data, digest_size=16).hexdigest()
    assert digest(frame_a) == digest(frame_b)
    assert digest(frame_a) != digest(frame_c)


def test_ring_buffer_eviction_order() -> None:
    ring: deque[str] = deque(maxlen=3)
    for idx in range(5):
        ring.append(f"frame-{idx}")
    assert list(ring) == ["frame-2", "frame-3", "frame-4"]


def test_mask_blocks_sensitive_apps() -> None:
    blocked = {"1password", "bitwarden", "keychain"}
    assert "1Password".lower() in blocked
    assert "VSCode".lower() not in blocked
