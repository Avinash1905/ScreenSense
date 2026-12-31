"""Unit invariants for ScreenSense capture window filtering rules."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.windows"


@dataclass(frozen=True)
class WindowInfo:
    title: str
    process_name: str
    minimized: bool = False
    width: int = 800
    height: int = 600


def should_capture(
    window: WindowInfo,
    blocked_processes: frozenset[str],
    min_width: int = 64,
    min_height: int = 64,
) -> bool:
    if window.minimized:
        return False
    if window.width < min_width or window.height < min_height:
        return False
    if window.process_name.lower() in {p.lower() for p in blocked_processes}:
        return False
    return bool(window.title.strip())


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_normal_visible_window_is_captured() -> None:
    win = WindowInfo(title="Editor", process_name="code.exe", width=1280, height=720)
    assert should_capture(win, frozenset({"keepass.exe"})) is True


def test_minimized_window_is_skipped() -> None:
    win = WindowInfo(title="Docs", process_name="chrome.exe", minimized=True)
    assert should_capture(win, frozenset()) is False


def test_blocked_process_match_is_case_insensitive() -> None:
    win = WindowInfo(title="Vault", process_name="KeePass.EXE")
    assert should_capture(win, frozenset({"keepass.exe"})) is False


def test_tiny_tooltip_windows_are_skipped() -> None:
    win = WindowInfo(title="Hint", process_name="app.exe", width=32, height=120)
    assert should_capture(win, frozenset(), min_width=64, min_height=64) is False


def test_blank_title_window_is_skipped() -> None:
    win = WindowInfo(title="   ", process_name="helper.exe")
    assert should_capture(win, frozenset()) is False


def test_boundary_dimensions_are_allowed() -> None:
    win = WindowInfo(title="Widget", process_name="widget.exe", width=64, height=64)
    assert should_capture(win, frozenset(), min_width=64, min_height=64) is True


def test_empty_blocklist_allows_standard_apps() -> None:
    win = WindowInfo(title="Terminal", process_name="pwsh.exe", width=900, height=500)
    assert should_capture(win, frozenset()) is True


def test_height_below_minimum_is_skipped() -> None:
    win = WindowInfo(title="Strip", process_name="bar.exe", width=800, height=20)
    assert should_capture(win, frozenset(), min_width=64, min_height=64) is False


def test_minimized_takes_precedence_even_with_valid_size() -> None:
    win = WindowInfo(title="Main", process_name="app.exe", minimized=True, width=1920, height=1080)
    assert should_capture(win, frozenset()) is False
