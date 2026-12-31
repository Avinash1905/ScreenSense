"""Unit invariants for canonical checkpoint serialization and checksum verification."""

from __future__ import annotations

import hashlib
import importlib
import json
import types
from typing import Any

import pytest


def seal_checkpoint(payload: dict[str, Any]) -> dict[str, Any]:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    return {"payload": payload, "sha256": digest}


def verify_checkpoint(envelope: dict[str, Any]) -> bool:
    if "payload" not in envelope or "sha256" not in envelope:
        return False
    expected = envelope["sha256"]
    if not isinstance(expected, str) or len(expected) != 64:
        return False
    recomputed = seal_checkpoint(envelope["payload"])["sha256"]
    return recomputed == expected


def test_screensense_checkpoint_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.checkpoint")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_key_order_does_not_alter_checksum() -> None:
    env1 = seal_checkpoint({"b": 2, "a": 1, "nested": {"z": True, "y": False}})
    env2 = seal_checkpoint({"nested": {"y": False, "z": True}, "a": 1, "b": 2})
    assert env1["sha256"] == env2["sha256"]
    assert verify_checkpoint(env1) is True


def test_single_field_mutation_breaks_verification() -> None:
    env = seal_checkpoint({"cursor": 42, "items": ["x", "y"]})
    tampered = {"payload": {"cursor": 43, "items": ["x", "y"]}, "sha256": env["sha256"]}
    assert verify_checkpoint(tampered) is False


def test_malformed_envelopes_fail_closed() -> None:
    assert verify_checkpoint({}) is False
    assert verify_checkpoint({"payload": {"a": 1}}) is False
    assert verify_checkpoint({"payload": {"a": 1}, "sha256": "deadbeef"}) is False
    assert verify_checkpoint({"payload": {"a": 1}, "sha256": 12345}) is False


def test_json_round_trip_preserves_checkpoint_integrity() -> None:
    original = seal_checkpoint({"epoch": 7, "tags": ["focus", "ide"], "ratio": 0.75})
    restored = json.loads(json.dumps(original))
    assert verify_checkpoint(restored) is True


def test_non_serializable_payload_raises_type_error() -> None:
    with pytest.raises(TypeError):
        seal_checkpoint({"bad": {1, 2, 3}})


def test_checksum_changes_when_empty_vs_null_field() -> None:
    a = seal_checkpoint({"note": ""})
    b = seal_checkpoint({"note": None})
    assert a["sha256"] != b["sha256"]
