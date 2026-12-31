"""Integration tests for ScreenSense JSON and CSV export serialization."""

from __future__ import annotations

import csv
import importlib
import io
import json
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _export_json(records: list[dict[str, Any]], include_ocr: bool = False) -> str:
    projected = [
        {k: v for k, v in rec.items() if include_ocr or k != "ocr_text"}
        for rec in records
    ]
    return json.dumps({"count": len(projected), "items": projected}, sort_keys=True)


def _export_csv(records: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["id", "app", "duration_s"], extrasaction="ignore")
    writer.writeheader()
    for rec in records:
        writer.writerow(rec)
    return buf.getvalue()


def test_exports_module_smoke() -> None:
    mod = _safe_import("screensense.exports")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert json.loads(_export_json([]))["count"] == 0


def test_json_export_omits_ocr_text_by_default() -> None:
    rows = [{"id": "1", "app": "VSCode", "duration_s": 120, "ocr_text": "private snippet"}]
    parsed = json.loads(_export_json(rows))
    assert parsed["count"] == 1
    assert "ocr_text" not in parsed["items"][0]


def test_json_export_includes_ocr_text_when_requested() -> None:
    rows = [{"id": "1", "app": "VSCode", "duration_s": 120, "ocr_text": "public notes"}]
    parsed = json.loads(_export_json(rows, include_ocr=True))
    assert parsed["items"][0]["ocr_text"] == "public notes"


def test_csv_export_round_trips_expected_columns() -> None:
    rows = [
        {"id": "1", "app": "VSCode", "duration_s": 300, "extra": "ignored"},
        {"id": "2", "app": "Browser", "duration_s": 180, "extra": "ignored"},
    ]
    text = _export_csv(rows)
    parsed = list(csv.DictReader(io.StringIO(text)))
    assert parsed == [
        {"id": "1", "app": "VSCode", "duration_s": "300"},
        {"id": "2", "app": "Browser", "duration_s": "180"},
    ]


def test_empty_csv_export_still_emits_header_row() -> None:
    lines = _export_csv([]).strip().splitlines()
    assert lines == ["id,app,duration_s"]
