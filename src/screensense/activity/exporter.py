"""CSV, JSON, and NDJSON timeline report exporters with optional redaction."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
import io
import json
from pathlib import Path
from typing import Sequence

CSV_COLUMNS = (
    "timestamp",
    "duration_seconds",
    "app_name",
    "category",
    "project",
    "is_idle",
    "window_title",
    "url",
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class ExportRecord:
    """Flat activity timeline record ready for serialization."""

    timestamp: datetime
    duration_seconds: float
    app_name: str
    category: str = "other"
    project: str = "unassigned"
    is_idle: bool = False
    window_title: str = ""
    url: str = ""


@dataclass(frozen=True)
class ExportOptions:
    """Privacy and formatting controls for exported activity reports."""

    redact_titles: bool = False
    redact_urls: bool = False
    include_idle: bool = True
    pretty_json: bool = True
    sanitize_csv_formulas: bool = True


def _sanitize_cell(value: str, enabled: bool) -> str:
    if enabled and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def _prepare_records(records: Sequence[ExportRecord], options: ExportOptions) -> list[ExportRecord]:
    filtered = [r for r in records if options.include_idle or not r.is_idle]
    filtered.sort(key=lambda r: r.timestamp)
    return filtered


def _record_to_dict(record: ExportRecord, options: ExportOptions) -> dict[str, object]:
    title = "[redacted]" if options.redact_titles and record.window_title else record.window_title
    url = "[redacted]" if options.redact_urls and record.url else record.url
    return {
        "timestamp": record.timestamp.isoformat(),
        "duration_seconds": round(max(0.0, record.duration_seconds), 3),
        "app_name": record.app_name,
        "category": record.category,
        "project": record.project,
        "is_idle": record.is_idle,
        "window_title": title,
        "url": url,
    }


def export_csv_string(
    records: Sequence[ExportRecord],
    options: ExportOptions | None = None,
) -> str:
    """Serialize timeline records to a UTF-8 CSV string."""
    opts = options or ExportOptions()
    rows = _prepare_records(records, opts)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for record in rows:
        payload = _record_to_dict(record, opts)
        safe_row = {
            key: _sanitize_cell(str(val), opts.sanitize_csv_formulas) if isinstance(val, str) else val
            for key, val in payload.items()
        }
        writer.writerow(safe_row)
    return buffer.getvalue()


def export_json_string(
    records: Sequence[ExportRecord],
    options: ExportOptions | None = None,
) -> str:
    """Serialize timeline records with a summary metadata envelope to JSON."""
    opts = options or ExportOptions()
    rows = _prepare_records(records, opts)
    active_sec = sum(max(0.0, r.duration_seconds) for r in rows if not r.is_idle)
    idle_sec = sum(max(0.0, r.duration_seconds) for r in rows if r.is_idle)
    envelope = {
        "schema_version": "1.0",
        "record_count": len(rows),
        "active_seconds": round(active_sec, 3),
        "idle_seconds": round(idle_sec, 3),
        "start": rows[0].timestamp.isoformat() if rows else None,
        "end": rows[-1].timestamp.isoformat() if rows else None,
        "redacted_titles": opts.redact_titles,
        "redacted_urls": opts.redact_urls,
        "events": [_record_to_dict(r, opts) for r in rows],
    }
    indent = 2 if opts.pretty_json else None
    return json.dumps(envelope, indent=indent, ensure_ascii=False) + "\n"


def export_ndjson_string(
    records: Sequence[ExportRecord],
    options: ExportOptions | None = None,
) -> str:
    """Serialize timeline records as newline-delimited JSON objects."""
    opts = options or ExportOptions()
    rows = _prepare_records(records, opts)
    lines = [json.dumps(_record_to_dict(r, opts), ensure_ascii=False) for r in rows]
    return "\n".join(lines) + ("\n" if lines else "")


def write_report(
    output_path: str | Path,
    records: Sequence[ExportRecord],
    fmt: str = "json",
    options: ExportOptions | None = None,
) -> Path:
    """Write a timeline report to disk in `csv`, `json`, or `ndjson` format."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = fmt.strip().lower()
    if normalized == "csv":
        content = export_csv_string(records, options)
    elif normalized == "json":
        content = export_json_string(records, options)
    elif normalized == "ndjson":
        content = export_ndjson_string(records, options)
    else:
        raise ValueError(f"Unsupported export format: {fmt!r}")
    target.write_text(content, encoding="utf-8")
    return target
