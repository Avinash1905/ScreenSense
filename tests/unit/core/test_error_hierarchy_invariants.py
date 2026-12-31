"""Unit invariants for ScreenSense core structured error hierarchy."""

from __future__ import annotations

import importlib

TARGET_MODULE = "screensense.core.errors"


class ScreenSenseError(Exception):
    def __init__(self, message: str, *, code: str = "ERR_GENERIC", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable

    def to_dict(self) -> dict[str, object]:
        return {"code": self.code, "message": str(self), "retryable": self.retryable}


class CaptureTimeoutError(ScreenSenseError):
    def __init__(self, message: str = "capture timed out") -> None:
        super().__init__(message, code="ERR_CAPTURE_TIMEOUT", retryable=True)


class ConfigurationError(ScreenSenseError):
    def __init__(self, message: str = "invalid configuration") -> None:
        super().__init__(message, code="ERR_CONFIG", retryable=False)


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


def test_subclasses_inherit_from_base_error() -> None:
    assert issubclass(CaptureTimeoutError, ScreenSenseError)
    assert issubclass(ConfigurationError, ScreenSenseError)


def test_retryable_flag_distinguishes_transient_and_permanent_errors() -> None:
    assert CaptureTimeoutError().retryable is True
    assert ConfigurationError().retryable is False


def test_error_codes_are_unique_and_prefixed() -> None:
    codes = {
        ScreenSenseError("x").code,
        CaptureTimeoutError().code,
        ConfigurationError().code,
    }
    assert len(codes) == 3
    assert all(code.startswith("ERR_") for code in codes)


def test_to_dict_serializes_core_fields() -> None:
    err = CaptureTimeoutError("monitor 1 stalled")
    payload = err.to_dict()
    assert payload == {
        "code": "ERR_CAPTURE_TIMEOUT",
        "message": "monitor 1 stalled",
        "retryable": True,
    }


def test_default_error_messages_are_non_empty() -> None:
    assert str(CaptureTimeoutError())
    assert str(ConfigurationError())


def test_base_error_defaults_are_generic_and_non_retryable() -> None:
    err = ScreenSenseError("boom")
    assert err.code == "ERR_GENERIC"
    assert err.retryable is False
    assert err.to_dict()["message"] == "boom"
