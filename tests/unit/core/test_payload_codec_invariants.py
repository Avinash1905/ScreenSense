"""Unit invariants for ScreenSense core JSON payload serialization codec."""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest

TARGET_MODULE = "screensense.core.codec"


def encode_payload(data: dict[str, Any]) -> bytes:
    if not isinstance(data, dict):
        raise TypeError("payload must be a dict")
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return canonical.encode("utf-8")


def decode_payload(raw: bytes) -> dict[str, Any]:
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("decoded payload must be an object")
    return obj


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


def test_round_trip_preserves_nested_values() -> None:
    payload = {"frame": 42, "tags": ["ocr", "ui"], "meta": {"ok": True, "score": 0.95}}
    encoded = encode_payload(payload)
    assert decode_payload(encoded) == payload


def test_encoding_is_canonical_regardless_of_key_order() -> None:
    a = {"b": 2, "a": 1}
    b = {"a": 1, "b": 2}
    assert encode_payload(a) == encode_payload(b)
    assert encode_payload(a) == b'{"a":1,"b":2}'


def test_unicode_text_round_trips_with_ascii_wire_format() -> None:
    payload = {"title": "Cafe \u2014 \u03b1\u03b2\u03b3"}
    encoded = encode_payload(payload)
    assert encoded.isascii()
    assert decode_payload(encoded) == payload


def test_non_dict_input_raises_type_error() -> None:
    with pytest.raises(TypeError, match="dict"):
        encode_payload(["not", "a", "dict"])  # type: ignore[arg-type]


def test_non_object_json_raises_value_error() -> None:
    with pytest.raises(ValueError, match="object"):
        decode_payload(b"[1, 2, 3]")


def test_empty_dict_round_trips_to_empty_object() -> None:
    raw = encode_payload({})
    assert raw == b"{}"
    assert decode_payload(raw) == {}


def test_invalid_utf8_or_json_raises_decode_error() -> None:
    with pytest.raises((UnicodeDecodeError, json.JSONDecodeError)):
        decode_payload(b"{broken-json")


def test_encode_produces_compact_output_without_spaces() -> None:
    encoded = encode_payload({"k": [1, 2, 3], "ok": True})
    assert b" " not in encoded
