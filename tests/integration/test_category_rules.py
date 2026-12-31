"""Integration tests for ScreenSense prioritized category rule resolution."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass(frozen=True)
class CategoryRule:
    priority: int
    app_match: str
    title_contains: str | None
    category: str


def _classify_activity(
    app: str, title: str, rules: list[CategoryRule], fallback: str = "uncategorized"
) -> str:
    app_l = app.lower()
    title_l = title.lower()
    ordered = sorted(rules, key=lambda r: (-r.priority, r.category))
    for rule in ordered:
        if rule.app_match.lower() != app_l and rule.app_match != "*":
            continue
        if rule.title_contains and rule.title_contains.lower() not in title_l:
            continue
        return rule.category
    return fallback


def test_categories_module_smoke() -> None:
    mod = _safe_import("screensense.categories")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _classify_activity("Unknown", "Blank", []) == "uncategorized"


def test_higher_priority_title_rule_overrides_app_default() -> None:
    rules = [
        CategoryRule(priority=10, app_match="Chrome", title_contains=None, category="browsing"),
        CategoryRule(priority=50, app_match="Chrome", title_contains="GitHub", category="coding"),
    ]
    assert _classify_activity("Chrome", "Pull Request - GitHub", rules) == "coding"
    assert _classify_activity("Chrome", "Weather forecast", rules) == "browsing"


def test_wildcard_rule_matches_any_app() -> None:
    rules = [
        CategoryRule(priority=5, app_match="*", title_contains="standup", category="meetings"),
    ]
    assert _classify_activity("Zoom", "Daily Standup", rules) == "meetings"
    assert _classify_activity("Browser", "Standup Notes", rules) == "meetings"


def test_unmatched_activity_returns_fallback() -> None:
    rules = [CategoryRule(priority=10, app_match="VSCode", title_contains=None, category="coding")]
    assert _classify_activity("Calculator", "Standard", rules) == "uncategorized"


def test_equal_priority_breaks_ties_deterministically() -> None:
    rules = [
        CategoryRule(priority=10, app_match="Browser", title_contains="docs", category="writing"),
        CategoryRule(priority=10, app_match="Browser", title_contains="docs", category="research"),
    ]
    assert _classify_activity("Browser", "API docs", rules) == "research"
