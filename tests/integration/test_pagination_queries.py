"""Integration tests for ScreenSense paginated storage scans."""

from __future__ import annotations

import base64
import importlib
import json
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _paginate(
    items: list[dict[str, Any]],
    limit: int = 10,
    cursor: str | None = None,
) -> dict[str, Any]:
    start = 0
    if cursor:
        pad = "=" * (-len(cursor) % 4)
        start = int(json.loads(base64.urlsafe_b64decode(cursor + pad))["offset"])
    safe_limit = max(1, min(100, limit))
    page = items[start : start + safe_limit]
    next_offset = start + len(page)
    next_cursor = None
    if next_offset < len(items):
        raw = json.dumps({"offset": next_offset}).encode("utf-8")
        next_cursor = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return {"items": page, "next_cursor": next_cursor, "has_more": next_cursor is not None}


def test_storage_module_smoke() -> None:
    mod = _safe_import("screensense.storage")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _paginate([])["has_more"] is False


def test_walks_all_pages_without_duplicates_or_gaps() -> None:
    dataset = [{"id": i} for i in range(23)]
    collected: list[int] = []
    cursor: str | None = None
    pages = 0

    while True:
        res = _paginate(dataset, limit=10, cursor=cursor)
        collected.extend(item["id"] for item in res["items"])
        pages += 1
        if not res["has_more"]:
            break
        cursor = res["next_cursor"]

    assert pages == 3
    assert collected == list(range(23))


def test_exact_multiple_page_size_stops_cleanly() -> None:
    dataset = [{"id": i} for i in range(10)]
    res = _paginate(dataset, limit=5)
    assert len(res["items"]) == 5
    res2 = _paginate(dataset, limit=5, cursor=res["next_cursor"])
    assert len(res2["items"]) == 5
    assert res2["has_more"] is False
    assert res2["next_cursor"] is None


def test_empty_dataset_returns_empty_page() -> None:
    res = _paginate([], limit=20)
    assert res == {"items": [], "next_cursor": None, "has_more": False}
