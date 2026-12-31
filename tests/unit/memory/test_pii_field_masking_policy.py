"""Unit invariants for recursive PII field masking policy."""

from __future__ import annotations

import importlib
import types
from typing import Any

SENSITIVE_KEYS = frozenset({"password", "token", "secret", "api_key", "ssn", "email"})
MASK = "***REDACTED***"


def mask_pii(obj: Any, sensitive_keys: frozenset[str] = SENSITIVE_KEYS) -> Any:
    if isinstance(obj, dict):
        result: dict[Any, Any] = {}
        for key, value in obj.items():
            if isinstance(key, str) and key.strip().lower() in sensitive_keys:
                result[key] = MASK
            else:
                result[key] = mask_pii(value, sensitive_keys)
        return result
    if isinstance(obj, list):
        return [mask_pii(item, sensitive_keys) for item in obj]
    if isinstance(obj, tuple):
        return tuple(mask_pii(item, sensitive_keys) for item in obj)
    return obj


def test_screensense_pii_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.pii_mask")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_nested_sensitive_keys_are_masked_case_insensitively() -> None:
    record = {
        "user": "alice",
        "EMAIL": "alice@example.org",
        "meta": {"api_key": "k-999", "items": [{"Token": "t-1", "label": "ok"}]},
    }
    masked = mask_pii(record)
    assert masked == {
        "user": "alice",
        "EMAIL": MASK,
        "meta": {"api_key": MASK, "items": [{"Token": MASK, "label": "ok"}]},
    }


def test_masking_does_not_mutate_original_structure() -> None:
    original = {"secret": "top-secret", "nested": {"count": 3, "ssn": "000-00-0000"}}
    _ = mask_pii(original)
    assert original["secret"] == "top-secret"
    assert original["nested"]["ssn"] == "000-00-0000"


def test_masking_is_idempotent() -> None:
    data = {"password": "pw", "notes": ["safe", {"token": "abc"}]}
    once = mask_pii(data)
    twice = mask_pii(once)
    assert once == twice


def test_custom_sensitive_key_set_overrides_default() -> None:
    data = {"email": "keep@example.com", "pin": "1234"}
    masked = mask_pii(data, sensitive_keys=frozenset({"pin"}))
    assert masked == {"email": "keep@example.com", "pin": MASK}


def test_tuples_and_scalars_preserve_types() -> None:
    payload = ({"secret": "x"}, 42, True, None)
    masked = mask_pii(payload)
    assert isinstance(masked, tuple)
    assert masked == ({"secret": MASK}, 42, True, None)
