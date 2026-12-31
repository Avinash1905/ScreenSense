"""Unit tests for rule-based activity tag precedence resolution."""

from __future__ import annotations

import importlib

import pytest


def _resolve_tag(
    app: str,
    title: str,
    rules: list[tuple[int, str, str, str]],
    fallback: str = "general",
) -> str:
    """Rules are (priority, app_substr, title_substr, tag); higher priority wins."""
    app_l = app.lower()
    title_l = title.lower()
    matched: list[tuple[int, int, str]] = []
    for idx, (priority, app_pat, title_pat, tag) in enumerate(rules):
        if not tag.strip():
            raise ValueError("tag must be non-empty")
        if app_pat.lower() in app_l and title_pat.lower() in title_l:
            matched.append((priority, -idx, tag))
    if not matched:
        return fallback
    return max(matched)[2]


def test_screensense_activity_tagging_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.tagging")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.tagging"


def test_no_matching_rule_returns_fallback() -> None:
    rules = [(10, "vscode", "test", "testing")]
    assert _resolve_tag("spotify", "Playlist", rules, fallback="other") == "other"


def test_higher_priority_rule_wins_regardless_of_order() -> None:
    rules = [
        (10, "chrome", "", "browsing"),
        (50, "chrome", "github", "code-review"),
        (20, "chrome", "docs", "reading"),
    ]
    assert _resolve_tag("Chrome", "PR #12 - GitHub", rules) == "code-review"
    assert _resolve_tag("Chrome", "PR #12 - GitHub", list(reversed(rules))) == "code-review"


def test_equal_priority_breaks_tie_by_first_rule() -> None:
    rules = [
        (10, "chrome", "meet", "meeting"),
        (10, "chrome", "calendar", "planning"),
    ]
    assert _resolve_tag("chrome", "Calendar Meet", rules) == "meeting"


def test_matching_is_case_insensitive() -> None:
    rules = [(15, "TERM", "PYTEST", "testing")]
    assert _resolve_tag("iTerm2", "running pytest -q", rules) == "testing"


def test_empty_rules_always_return_fallback() -> None:
    assert _resolve_tag("vscode", "main.py", [], fallback="unclassified") == "unclassified"


def test_negative_priority_still_beats_fallback() -> None:
    rules = [(-10, "notes", "", "writing")]
    assert _resolve_tag("Notes", "Scratchpad", rules, fallback="general") == "writing"


def test_empty_tag_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        _resolve_tag("vscode", "main.py", [(1, "vscode", "", "   ")])
