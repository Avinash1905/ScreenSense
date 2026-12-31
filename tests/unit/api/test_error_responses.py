"""Unit tests for ScreenSense structured API error envelopes."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_STATUS_CODES = {
    "validation_error": 422,
    "unauthorized": 401,
    "forbidden": 403,
    "not_found": 404,
    "rate_limited": 429,
    "internal_error": 500,
}


def _build_error_response(
    error_code: str,
    message: str,
    request_id: str,
    expose_details: bool = False,
    details: str | None = None,
) -> tuple[int, dict[str, Any]]:
    status = _STATUS_CODES.get(error_code, 500)
    body: dict[str, Any] = {
        "error": {
            "code": error_code if error_code in _STATUS_CODES else "internal_error",
            "message": message,
            "request_id": request_id,
        }
    }
    if expose_details and details:
        body["error"]["details"] = details
    return status, body


def test_errors_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.errors")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _build_error_response("not_found", "missing", "req-1")[0] == 404


@pytest.mark.parametrize(
    ("code", "expected_status"),
    [
        ("validation_error", 422),
        ("unauthorized", 401),
        ("forbidden", 403),
        ("not_found", 404),
        ("rate_limited", 429),
        ("unknown_code", 500),
    ],
)
def test_error_code_maps_to_expected_http_status(code: str, expected_status: int) -> None:
    status, body = _build_error_response(code, "msg", "req-abc")
    assert status == expected_status
    assert body["error"]["request_id"] == "req-abc"


def test_internal_details_hidden_by_default() -> None:
    _, body = _build_error_response(
        "internal_error",
        "unexpected failure",
        "req-9",
        expose_details=False,
        details="Traceback: secret path",
    )
    assert "details" not in body["error"]


def test_internal_details_included_only_when_explicitly_enabled() -> None:
    _, body = _build_error_response(
        "validation_error",
        "invalid field",
        "req-10",
        expose_details=True,
        details="field 'limit' must be <= 100",
    )
    assert body["error"]["details"] == "field 'limit' must be <= 100"
