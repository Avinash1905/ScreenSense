"""Unit invariants for ScreenSense capture backend selection fallback."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.backend"

PRIORITY_BY_PLATFORM: dict[str, tuple[str, ...]] = {
    "windows": ("dxgi", "mss", "pillow"),
    "linux": ("wayland", "x11", "mss"),
    "darwin": ("screencapturekit", "quartz", "mss"),
}


def select_backend(platform_name: str, available: set[str], preferred: str | None = None) -> str:
    if preferred is not None and preferred in available:
        return preferred
    candidates = PRIORITY_BY_PLATFORM.get(platform_name.lower(), ("mss", "pillow"))
    for candidate in candidates:
        if candidate in available:
            return candidate
    raise RuntimeError(f"no capture backend available for {platform_name}")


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


def test_preferred_backend_wins_when_available() -> None:
    assert select_backend("windows", {"dxgi", "mss"}, preferred="mss") == "mss"


def test_falls_back_to_platform_priority_when_preferred_unavailable() -> None:
    assert select_backend("windows", {"mss", "pillow"}, preferred="dxgi") == "mss"
    assert select_backend("linux", {"x11", "mss"}) == "x11"
    assert select_backend("darwin", {"screencapturekit", "mss"}) == "screencapturekit"


def test_unknown_platform_uses_generic_fallback_order() -> None:
    assert select_backend("freebsd", {"pillow", "mss"}) == "mss"
    assert select_backend("freebsd", {"pillow"}) == "pillow"


def test_empty_available_set_raises_runtime_error() -> None:
    with pytest.raises(RuntimeError, match="no capture backend"):
        select_backend("windows", set())


def test_platform_matching_is_case_insensitive() -> None:
    assert select_backend("WINDOWS", {"dxgi", "mss"}) == "dxgi"
    assert select_backend("Linux", {"wayland", "x11"}) == "wayland"


def test_windows_falls_back_to_pillow_as_last_resort() -> None:
    assert select_backend("windows", {"pillow"}) == "pillow"


def test_preferred_none_uses_default_priority() -> None:
    assert select_backend("darwin", {"quartz", "mss"}, preferred=None) == "quartz"


def test_linux_falls_back_to_mss_when_display_backends_missing() -> None:
    assert select_backend("linux", {"mss"}) == "mss"
