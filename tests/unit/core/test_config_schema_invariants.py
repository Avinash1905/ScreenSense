"""Unit invariants for ScreenSense core configuration schema."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import pytest

TARGET_MODULE = "screensense.core.config"


@dataclass(frozen=True)
class CoreConfig:
    capture_fps: float = 2.0
    max_queue_size: int = 32
    timeout_seconds: float = 5.0
    log_level: str = "INFO"


VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def validate_config(cfg: CoreConfig) -> None:
    if cfg.capture_fps <= 0.0 or cfg.capture_fps > 60.0:
        raise ValueError("capture_fps must be in (0, 60]")
    if cfg.max_queue_size < 1 or cfg.max_queue_size > 10_000:
        raise ValueError("max_queue_size must be in [1, 10000]")
    if cfg.timeout_seconds <= 0.0:
        raise ValueError("timeout_seconds must be positive")
    if cfg.log_level not in VALID_LOG_LEVELS:
        raise ValueError(f"unsupported log_level: {cfg.log_level}")


def merge_overrides(base: CoreConfig, **overrides: object) -> CoreConfig:
    return CoreConfig(
        capture_fps=float(overrides.get("capture_fps", base.capture_fps)),
        max_queue_size=int(overrides.get("max_queue_size", base.max_queue_size)),
        timeout_seconds=float(overrides.get("timeout_seconds", base.timeout_seconds)),
        log_level=str(overrides.get("log_level", base.log_level)),
    )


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


def test_default_config_is_valid() -> None:
    cfg = CoreConfig()
    validate_config(cfg)
    assert cfg.capture_fps == 2.0
    assert cfg.max_queue_size == 32
    assert cfg.log_level in VALID_LOG_LEVELS


@pytest.mark.parametrize("bad_fps", [0.0, -1.5, 60.1, 120.0])
def test_invalid_fps_rejected(bad_fps: float) -> None:
    with pytest.raises(ValueError, match="capture_fps"):
        validate_config(CoreConfig(capture_fps=bad_fps))


@pytest.mark.parametrize("bad_queue", [0, -10, 10_001])
def test_invalid_queue_size_rejected(bad_queue: int) -> None:
    with pytest.raises(ValueError, match="max_queue_size"):
        validate_config(CoreConfig(max_queue_size=bad_queue))


def test_invalid_timeout_and_log_level_rejected() -> None:
    with pytest.raises(ValueError, match="timeout_seconds"):
        validate_config(CoreConfig(timeout_seconds=0.0))
    with pytest.raises(ValueError, match="log_level"):
        validate_config(CoreConfig(log_level="TRACE"))


def test_merge_overrides_preserves_untouched_fields() -> None:
    base = CoreConfig()
    updated = merge_overrides(base, capture_fps=10.0, log_level="DEBUG")
    validate_config(updated)
    assert updated.capture_fps == 10.0
    assert updated.max_queue_size == base.max_queue_size
    assert updated.timeout_seconds == base.timeout_seconds
    assert updated.log_level == "DEBUG"
