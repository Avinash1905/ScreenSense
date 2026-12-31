"""Tests for BM25, vector, hybrid search, and PII redaction patterns."""

from __future__ import annotations

import re

import pytest

from screensense.api.routes_insights import run_search
from screensense.api.schemas import SearchRequest


@pytest.mark.parametrize("mode", ["bm25", "vector", "hybrid"])
def test_search_modes_rank_relevant_frame_first(app_state, mode: str) -> None:
    response = run_search(app_state, SearchRequest(query="FastAPI middleware", mode=mode))
    assert response["mode"] == mode
    assert response["total"] >= 1
    assert response["hits"][0]["frame_id"] == "frame-003"


def test_search_app_filter(app_state) -> None:
    response = run_search(
        app_state,
        SearchRequest(query="search", mode="hybrid", app_filter="VSCode"),
    )
    assert response["total"] >= 1
    assert all(hit["app_name"] == "VSCode" for hit in response["hits"])


def test_search_rejects_invalid_mode(app_state) -> None:
    with pytest.raises(ValueError, match="Unsupported search mode"):
        run_search(app_state, SearchRequest(query="test", mode="fuzzy"))


def test_pii_redaction_patterns() -> None:
    email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    token_re = re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")
    sample = "Contact alice@example.com with key sk-1234567890abcdef1234"
    redacted = token_re.sub("[REDACTED_TOKEN]", email_re.sub("[REDACTED_EMAIL]", sample))
    assert "alice@example.com" not in redacted
    assert "sk-1234567890abcdef1234" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_TOKEN]" in redacted
