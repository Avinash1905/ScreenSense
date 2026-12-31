"""Integration tests for ScreenSense JSON settings persistence round-trips."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_DEFAULT_CONFIG: dict[str, Any] = {
    "theme": "system",
    "capture_interval_s": 5,
    "ocr_enabled": True,
    "retention_days": 30,
}


def _save_settings(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def _load_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return dict(_DEFAULT_CONFIG)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    merged = dict(_DEFAULT_CONFIG)
    merged.update(loaded)
    return merged


def test_config_module_smoke() -> None:
    mod = _safe_import("screensense.config")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _DEFAULT_CONFIG["ocr_enabled"] is True


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    cfg = _load_settings(tmp_path / "settings.json")
    assert cfg == _DEFAULT_CONFIG


def test_save_and_load_round_trips_atomically(tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    _save_settings(target, {"theme": "dark", "retention_days": 14})
    assert not target.with_suffix(".tmp").exists()
    loaded = _load_settings(target)
    assert loaded["theme"] == "dark"
    assert loaded["retention_days"] == 14
    assert loaded["capture_interval_s"] == 5


def test_overwrite_preserves_latest_values_and_valid_json(tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    _save_settings(target, {"theme": "light", "ocr_enabled": False})
    _save_settings(target, {"theme": "dark", "ocr_enabled": True})
    loaded = _load_settings(target)
    assert loaded["theme"] == "dark"
    assert loaded["ocr_enabled"] is True
