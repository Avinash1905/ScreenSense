"""Structured exception hierarchy for ScreenSense."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ErrorDetail:
    """Serializable snapshot of a structured exception."""

    code: str
    message: str
    error_type: str
    retryable: bool = False
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert error detail into a JSON-compatible dictionary."""
        return {
            "code": self.code,
            "message": self.message,
            "error_type": self.error_type,
            "retryable": self.retryable,
            "context": dict(self.context),
        }


class ScreenSenseError(Exception):
    """Base exception for all domain errors raised by ScreenSense."""

    default_code: str = "SCREENSENSE_ERROR"
    default_retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        retryable: bool | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.retryable = self.default_retryable if retryable is None else retryable
        self.context: dict[str, Any] = dict(context) if context else {}

    def to_detail(self) -> ErrorDetail:
        """Build an ErrorDetail snapshot describing this exception."""
        return ErrorDetail(
            code=self.code,
            message=self.message,
            error_type=type(self).__name__,
            retryable=self.retryable,
            context=dict(self.context),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this exception to a dictionary."""
        return self.to_detail().to_dict()

    def with_context(self, **extra: Any) -> ScreenSenseError:
        """Attach additional context metadata and return self."""
        self.context.update(extra)
        return self

    def __str__(self) -> str:
        if not self.context:
            return f"[{self.code}] {self.message}"
        pairs = ", ".join(f"{key}={value!r}" for key, value in sorted(self.context.items()))
        return f"[{self.code}] {self.message} ({pairs})"


class ConfigurationError(ScreenSenseError):
    """Raised when configuration values are missing or invalid."""

    default_code = "CONFIG_ERROR"


class ValidationError(ScreenSenseError):
    """Raised when input data violates domain constraints."""

    default_code = "VALIDATION_ERROR"


class CaptureError(ScreenSenseError):
    """Raised when a capture source fails to acquire a frame."""

    default_code = "CAPTURE_ERROR"
    default_retryable = True


class MonitorNotFoundError(CaptureError):
    """Raised when a requested monitor identifier is unknown."""

    default_code = "MONITOR_NOT_FOUND"
    default_retryable = False


class PrivacyViolationError(ScreenSenseError):
    """Raised when an operation would expose a restricted window or region."""

    default_code = "PRIVACY_VIOLATION"


class BufferError(ScreenSenseError):
    """Raised on invalid frame buffer operations."""

    default_code = "BUFFER_ERROR"


class StorageError(ScreenSenseError):
    """Raised when ledger or retention operations fail."""

    default_code = "STORAGE_ERROR"
    default_retryable = True


class VisionError(ScreenSenseError):
    """Raised when image preprocessing, diffing, or layout analysis fails."""

    default_code = "VISION_ERROR"


class OcrError(VisionError):
    """Raised when OCR execution or output parsing fails."""

    default_code = "OCR_ERROR"
    default_retryable = True


class PluginError(ScreenSenseError):
    """Raised for plugin registration or dependency resolution failures."""

    default_code = "PLUGIN_ERROR"


class CacheError(ScreenSenseError):
    """Raised when a cache operation fails unexpectedly."""

    default_code = "CACHE_ERROR"


class ResilienceError(ScreenSenseError):
    """Base error for retry, rate limit, and circuit breaker failures."""

    default_code = "RESILIENCE_ERROR"
    default_retryable = True


class CircuitOpenError(ResilienceError):
    """Raised when a call is rejected by an open circuit breaker."""

    default_code = "CIRCUIT_OPEN"


class RetryExhaustedError(ResilienceError):
    """Raised when all retry attempts for an operation fail."""

    default_code = "RETRY_EXHAUSTED"
    default_retryable = False


class OperationTimeoutError(ResilienceError):
    """Raised when an operation exceeds its allotted timeout."""

    default_code = "OPERATION_TIMEOUT"


ERROR_CLASS_BY_CODE: dict[str, type[ScreenSenseError]] = {
    cls.default_code: cls
    for cls in (
        ScreenSenseError,
        ConfigurationError,
        ValidationError,
        CaptureError,
        MonitorNotFoundError,
        PrivacyViolationError,
        BufferError,
        StorageError,
        VisionError,
        OcrError,
        PluginError,
        CacheError,
        ResilienceError,
        CircuitOpenError,
        RetryExhaustedError,
        OperationTimeoutError,
    )
}


def build_error_from_code(
    code: str,
    message: str,
    *,
    context: Mapping[str, Any] | None = None,
) -> ScreenSenseError:
    """Reconstruct a ScreenSenseError subclass from its registered code."""
    cls = ERROR_CLASS_BY_CODE.get(code, ScreenSenseError)
    return cls(message, code=code, context=context)


def format_error_chain(exc: BaseException) -> list[dict[str, Any]]:
    """Flatten an exception and its __cause__ chain into structured records."""
    chain: list[dict[str, Any]] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, ScreenSenseError):
            chain.append(current.to_dict())
        else:
            chain.append(
                {
                    "code": "UNHANDLED_ERROR",
                    "message": str(current),
                    "error_type": type(current).__name__,
                    "retryable": False,
                    "context": {},
                }
            )
        current = current.__cause__
    return chain
