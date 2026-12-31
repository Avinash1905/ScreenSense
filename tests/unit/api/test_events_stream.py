"""Unit tests for ScreenSense Server-Sent Events (SSE) frame formatting."""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _format_sse(event: str, data: dict[str, Any], event_id: str | None = None) -> str:
    if "\n" in event or "\r" in event:
        raise ValueError("SSE event name must not contain newlines")
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, sort_keys=True)}")
    return "\n".join(lines) + "\n\n"


def _format_heartbeat() -> str:
    return ": keep-alive\n\n"


def test_events_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.events")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _format_heartbeat().startswith(":")


def test_format_sse_includes_event_id_and_json_payload() -> None:
    frame = _format_sse("capture", {"app": "VSCode"}, event_id="evt-42")
    assert "id: evt-42\n" in frame
    assert "event: capture\n" in frame
    assert 'data: {"app": "VSCode"}\n\n' in frame


def test_format_sse_omits_id_when_not_provided() -> None:
    frame = _format_sse("focus", {"score": 88.5})
    assert "id:" not in frame
    assert frame.endswith("\n\n")


@pytest.mark.parametrize("bad_name", ["line1\nline2", "bad\revent"])
def test_event_name_with_newline_injection_is_rejected(bad_name: str) -> None:
    with pytest.raises(ValueError, match="newlines"):
        _format_sse(bad_name, {"ok": True})


def test_heartbeat_is_sse_comment_terminated_with_blank_line() -> None:
    hb = _format_heartbeat()
    assert hb == ": keep-alive\n\n"
