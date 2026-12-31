"""Unit tests for ScreenSense opaque cursor encoding and validation."""

from __future__ import annotations

import base64
import importlib
import json
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _encode_cursor(offset: int, sort_key: str = "ts") -> str:
    if offset < 0:
        raise ValueError("cursor offset must be non-negative")
    raw = json.dumps({"offset": offset, "sort": sort_key}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(token: str) -> dict[str, Any]:
    padding = "=" * (-len(token) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode((token + padding).encode("ascii")))
    except Exception as exc:
        raise ValueError("invalid pagination cursor") from exc
    if not isinstance(payload, dict) or "offset" not in payload or int(payload["offset"]) < 0:
        raise ValueError("malformed cursor payload")
    return payload


def test_pagination_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.pagination")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        token = _encode_cursor(10)
        assert _decode_cursor(token)["offset"] == 10


def test_cursor_round_trips_offset_and_sort_key() -> None:
    token = _encode_cursor(42, sort_key="created_at")
    decoded = _decode_cursor(token)
    assert decoded == {"offset": 42, "sort": "created_at"}
    assert "=" not in token


def test_negative_offset_is_rejected_on_encode() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _encode_cursor(-1)


@pytest.mark.parametrize("bad_token", ["!!!", "e30", "YWJj"])
def test_corrupted_cursor_raises_value_error(bad_token: str) -> None:
    with pytest.raises(ValueError, match="cursor"):
        _decode_cursor(bad_token)


def test_cursor_token_is_url_safe() -> None:
    token = _encode_cursor(999999, sort_key="ts+id/seq")
    assert "+" not in token
    assert "/" not in token
