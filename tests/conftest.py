"""Shared pytest fixtures for ScreenSense test suites."""

from __future__ import annotations

import time
from typing import Any, Dict, List

import pytest

from screensense.api.app import AppConfig, ScreenSenseState


@pytest.fixture
def sample_frames() -> List[Dict[str, Any]]:
    base_ts = time.time() - 3600.0
    return [
        {
            "frame_id": "frame-001",
            "timestamp": base_ts + 0.0,
            "app_name": "VSCode",
            "window_title": "app.py - ScreenSense",
            "ocr_text": "def create_app(config=None): return FastAPI()",
            "diff_score": 0.42,
            "redacted": False,
            "tags": ["coding"],
        },
        {
            "frame_id": "frame-002",
            "timestamp": base_ts + 300.0,
            "app_name": "VSCode",
            "window_title": "routes_insights.py - ScreenSense",
            "ocr_text": "hybrid bm25 vector search focus score digest",
            "diff_score": 0.31,
            "redacted": False,
            "tags": ["coding"],
        },
        {
            "frame_id": "frame-003",
            "timestamp": base_ts + 660.0,
            "app_name": "Browser",
            "window_title": "FastAPI Documentation",
            "ocr_text": "middleware request headers OpenAPI schema",
            "diff_score": 0.78,
            "redacted": False,
            "tags": ["docs"],
        },
    ]


@pytest.fixture
def app_state(sample_frames: List[Dict[str, Any]]) -> ScreenSenseState:
    return ScreenSenseState(
        config=AppConfig(retention_days=14),
        frames=[dict(f) for f in sample_frames],
        routines=[
            {
                "routine_id": "rtn-1",
                "name": "Morning Triage",
                "confidence": 0.86,
                "steps": ["Open IDE", "Check PR reviews"],
                "enabled": False,
            }
        ],
        privacy_rules=[
            {
                "rule_id": "rule-1",
                "pattern": "1Password",
                "action": "block",
                "scope": "app",
                "enabled": True,
            }
        ],
    )
