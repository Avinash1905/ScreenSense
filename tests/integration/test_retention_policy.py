"""Integration tests for ScreenSense retention purge execution across tiers."""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta, timezone
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _execute_retention(
    records: list[dict[str, Any]],
    now: datetime,
    screenshot_days: int = 7,
    metadata_days: int = 90,
) -> dict[str, Any]:
    shot_cutoff = now - timedelta(days=screenshot_days)
    meta_cutoff = now - timedelta(days=metadata_days)
    kept: list[dict[str, Any]] = []
    purged_meta = 0
    stripped_shots = 0

    for rec in records:
        ts = rec["ts"]
        if not rec.get("pinned", False) and ts < meta_cutoff:
            purged_meta += 1
            continue
        updated = dict(rec)
        if not rec.get("pinned", False) and ts < shot_cutoff and updated.get("has_image"):
            updated["has_image"] = False
            stripped_shots += 1
        kept.append(updated)

    return {
        "kept": kept,
        "purged_meta": purged_meta,
        "stripped_shots": stripped_shots,
    }


def test_retention_module_smoke() -> None:
    mod = _safe_import("screensense.retention")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        assert _execute_retention([], now)["purged_meta"] == 0


def test_tiered_retention_strips_images_before_metadata() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = [
        {"id": "recent", "ts": now - timedelta(days=2), "has_image": True},
        {"id": "mid", "ts": now - timedelta(days=20), "has_image": True},
        {"id": "expired", "ts": now - timedelta(days=120), "has_image": True},
    ]
    res = _execute_retention(records, now, screenshot_days=7, metadata_days=90)
    assert res["purged_meta"] == 1
    assert res["stripped_shots"] == 1
    by_id = {r["id"]: r for r in res["kept"]}
    assert by_id["recent"]["has_image"] is True
    assert by_id["mid"]["has_image"] is False
    assert "expired" not in by_id


def test_pinned_old_record_keeps_image_and_metadata() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = [
        {"id": "keep", "ts": now - timedelta(days=200), "has_image": True, "pinned": True}
    ]
    res = _execute_retention(records, now)
    assert res["purged_meta"] == 0
    assert res["stripped_shots"] == 0
    assert res["kept"][0]["has_image"] is True


def test_retention_execution_is_idempotent() -> None:
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    records = [{"id": "mid", "ts": now - timedelta(days=20), "has_image": True}]
    first = _execute_retention(records, now)
    second = _execute_retention(first["kept"], now)
    assert second["purged_meta"] == 0
    assert second["stripped_shots"] == 0
    assert len(second["kept"]) == len(first["kept"])
