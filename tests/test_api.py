"""Tests for ScreenSense API schemas, middleware, routes, SDK, and CLI."""

from __future__ import annotations

import json

import pytest

from screensense import cli
from screensense.api.app import AppConfig, create_app
from screensense.api.client import ScreenSenseClient
from screensense.api.middleware import (
    REQUEST_ID_HEADER,
    RateLimitExceeded,
    RequestContext,
    SlidingWindowRateLimiter,
    apply_response_headers,
    generate_request_id,
)
from screensense.api.routes_insights import generate_daily_digest
from screensense.api.routes_timeline import (
    control_capture,
    delete_frame_by_id,
    get_frame_by_id,
    list_timeline_frames,
)
from screensense.api.schemas import (
    CaptureControlRequest,
    FrameRecord,
    HealthResponse,
    serialize_model,
)


def test_schemas_serialize_round_trip() -> None:
    health = HealthResponse(status="ok", frame_count=5)
    data = serialize_model(health)
    assert data["status"] == "ok"
    assert data["frame_count"] == 5

    frame = FrameRecord(frame_id="f1", timestamp=123.0, app_name="VSCode")
    assert serialize_model(frame)["app_name"] == "VSCode"


def test_generate_request_id_sanitizes_input() -> None:
    assert generate_request_id("req-abc_123.9") == "req-abc_123.9"
    generated = generate_request_id("invalid id with spaces\r\n")
    assert len(generated) == 32
    assert " " not in generated


def test_rate_limiter_sliding_window() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=10.0)
    assert limiter.check("10.0.0.1", now=0.0) is True
    assert limiter.check("10.0.0.1", now=1.0) is True
    assert limiter.check("10.0.0.1", now=2.0) is False
    assert limiter.remaining("10.0.0.1", now=2.0) == 0

    with pytest.raises(RateLimitExceeded):
        limiter.check_or_raise("10.0.0.1", now=3.0)

    # After window elapses, requests are allowed again.
    assert limiter.check("10.0.0.1", now=12.0) is True


def test_apply_response_headers_sets_security_headers() -> None:
    ctx = RequestContext(request_id="rid-42", method="GET", path="/health")
    headers: dict[str, str] = {}
    apply_response_headers(headers, ctx)
    assert headers[REQUEST_ID_HEADER] == "rid-42"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"


def test_timeline_and_capture_lifecycle(app_state) -> None:
    tl = list_timeline_frames(app_state, app_name="VSCode")
    assert tl["total"] == 2

    assert get_frame_by_id(app_state, "frame-001") is not None
    assert delete_frame_by_id(app_state, "frame-001") is True
    assert get_frame_by_id(app_state, "frame-001") is None

    res = control_capture(
        app_state,
        CaptureControlRequest(action="snapshot", app_name="Terminal", ocr_text="pytest -q"),
    )
    assert res["frame_id"] is not None

    control_capture(app_state, CaptureControlRequest(action="pause"))
    with pytest.raises(RuntimeError, match="privacy pause"):
        control_capture(app_state, CaptureControlRequest(action="snapshot"))


def test_digest_generation(app_state) -> None:
    digest = generate_daily_digest(app_state, date_str="2026-12-31")
    assert digest["date"] == "2026-12-31"
    assert digest["frame_count"] == 3
    assert len(digest["highlights"]) >= 1


def test_client_url_and_headers() -> None:
    client = ScreenSenseClient(base_url="http://localhost:9000/", api_key="secret")
    url = client._build_url("/api/v1/timeline", {"limit": 10, "app_name": None})
    assert url == "http://localhost:9000/api/v1/timeline?limit=10"
    assert client._headers()["X-API-Key"] == "secret"


def test_cli_health_with_stub_client(capsys: pytest.CaptureFixture[str]) -> None:
    class _StubClient:
        def health(self):
            return {"status": "ok", "version": "0.1.0"}

    rc = cli.main(["health", "--compact"], client_factory=lambda _u, _k: _StubClient())  # type: ignore[return-value]
    assert rc == 0
    output = json.loads(capsys.readouterr().out)
    assert output == {"status": "ok", "version": "0.1.0"}


def test_create_app_with_custom_config() -> None:
    app = create_app(AppConfig(title="Test SS", retention_days=7))
    assert app is not None
