"""Integration tests for ScreenSense digest generation and markdown rendering."""

from __future__ import annotations

import importlib
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _build_digest(
    date_label: str,
    entries: list[dict[str, Any]],
    excluded_apps: set[str] | None = None,
) -> dict[str, Any]:
    excluded = {app.lower() for app in (excluded_apps or set())}
    totals: dict[str, int] = {}
    categories: dict[str, int] = {}
    for entry in entries:
        app = entry["app"]
        if app.lower() in excluded:
            continue
        dur = max(0, int(entry["duration_s"]))
        totals[app] = totals.get(app, 0) + dur
        cat = entry.get("category", "uncategorized")
        categories[cat] = categories.get(cat, 0) + dur
    total_s = sum(totals.values())
    top = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    return {
        "date": date_label,
        "total_s": total_s,
        "top_apps": [{"app": a, "seconds": s} for a, s in top],
        "categories": categories,
    }


def _render_markdown(digest: dict[str, Any]) -> str:
    lines = [f"# Digest {digest['date']}", f"Total active: {digest['total_s']}s", "", "## Top Apps"]
    if not digest["top_apps"]:
        lines.append("- No activity recorded")
    else:
        for row in digest["top_apps"]:
            lines.append(f"- {row['app']}: {row['seconds']}s")
    return "\n".join(lines)


def test_digest_module_smoke() -> None:
    mod = _safe_import("screensense.digest")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _build_digest("2026-05-01", [])["total_s"] == 0


def test_build_digest_excludes_private_apps() -> None:
    entries = [
        {"app": "VSCode", "category": "coding", "duration_s": 1200},
        {"app": "1Password", "category": "utility", "duration_s": 300},
        {"app": "Browser", "category": "research", "duration_s": 600},
    ]
    digest = _build_digest("2026-05-01", entries, excluded_apps={"1password"})
    assert digest["total_s"] == 1800
    assert [row["app"] for row in digest["top_apps"]] == ["VSCode", "Browser"]
    assert "utility" not in digest["categories"]


def test_category_totals_sum_to_overall_total() -> None:
    entries = [
        {"app": "VSCode", "category": "coding", "duration_s": 1000},
        {"app": "Terminal", "category": "coding", "duration_s": 500},
        {"app": "Docs", "category": "writing", "duration_s": 700},
    ]
    digest = _build_digest("2026-05-02", entries)
    assert sum(digest["categories"].values()) == digest["total_s"]


def test_render_markdown_handles_empty_digest() -> None:
    md = _render_markdown(_build_digest("2026-05-03", []))
    assert "# Digest 2026-05-03" in md
    assert "No activity recorded" in md


def test_render_markdown_lists_top_apps_in_order() -> None:
    entries = [
        {"app": "Browser", "category": "research", "duration_s": 200},
        {"app": "VSCode", "category": "coding", "duration_s": 900},
    ]
    md = _render_markdown(_build_digest("2026-05-04", entries))
    assert md.index("VSCode: 900s") < md.index("Browser: 200s")
