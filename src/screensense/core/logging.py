"""Structured logging and correlation context utilities for ScreenSense."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

DEFAULT_REDACTED_KEYS: frozenset[str] = frozenset(
    {"password", "secret", "token", "api_key", "authorization", "cookie", "ocr_text"}
)
REDACTED_VALUE = "[REDACTED]"

_correlation_context: ContextVar[dict[str, Any]] = ContextVar(
    "screensense_correlation_context",
    default={},
)


def get_context() -> dict[str, Any]:
    """Return a shallow copy of the current correlation context."""
    return dict(_correlation_context.get())


@contextmanager
def bind_context(**fields: Any) -> Iterator[dict[str, Any]]:
    """Temporarily merge key/value fields into the correlation context."""
    merged = dict(_correlation_context.get())
    merged.update({key: value for key, value in fields.items() if value is not None})
    token = _correlation_context.set(merged)
    try:
        yield dict(merged)
    finally:
        _correlation_context.reset(token)


def clear_context() -> None:
    """Reset the correlation context for the current execution scope."""
    _correlation_context.set({})


def redact_mapping(
    data: Mapping[str, Any],
    *,
    sensitive_keys: frozenset[str] = DEFAULT_REDACTED_KEYS,
) -> dict[str, Any]:
    """Recursively redact sensitive keys in a mapping."""
    result: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in sensitive_keys:
            result[key] = REDACTED_VALUE
        elif isinstance(value, Mapping):
            result[key] = redact_mapping(value, sensitive_keys=sensitive_keys)
        elif isinstance(value, list):
            result[key] = [
                redact_mapping(item, sensitive_keys=sensitive_keys)
                if isinstance(item, Mapping)
                else item
                for item in value
            ]
        else:
            result[key] = value
    return result


class RedactingFilter(logging.Filter):
    """Logging filter that injects correlation context and redacts extra fields."""

    def __init__(self, sensitive_keys: frozenset[str] = DEFAULT_REDACTED_KEYS) -> None:
        super().__init__()
        self.sensitive_keys = frozenset(k.lower() for k in sensitive_keys)

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach redacted structured fields and correlation context to the record."""
        ctx = redact_mapping(get_context(), sensitive_keys=self.sensitive_keys)
        record.correlation_context = ctx  # type: ignore[attr-defined]
        extra = getattr(record, "structured_fields", None)
        if isinstance(extra, Mapping):
            record.structured_fields = redact_mapping(  # type: ignore[attr-defined]
                extra,
                sensitive_keys=self.sensitive_keys,
            )
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON documents."""

    def __init__(self, service_name: str = "screensense") -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a LogRecord into a JSON object string."""
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()
        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "service": self.service_name,
            "logger": record.name,
            "message": record.getMessage(),
        }
        ctx = getattr(record, "correlation_context", None)
        if ctx:
            payload["context"] = ctx
        fields = getattr(record, "structured_fields", None)
        if fields:
            payload["fields"] = fields
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, sort_keys=True)


class KeyValueFormatter(logging.Formatter):
    """Human-readable key=value formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        """Render a LogRecord as a compact key=value line."""
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%H:%M:%S")
        parts = [timestamp, record.levelname, record.name, record.getMessage()]
        ctx = getattr(record, "correlation_context", None) or {}
        fields = getattr(record, "structured_fields", None) or {}
        combined = {**ctx, **fields}
        if combined:
            kv = " ".join(f"{k}={v!r}" for k, v in sorted(combined.items()))
            parts.append(f"| {kv}")
        line = " ".join(parts)
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line


def configure_logging(
    *,
    level: str = "INFO",
    json_output: bool = True,
    service_name: str = "screensense",
    logger_name: str = "screensense",
    stream: Any | None = None,
) -> logging.Logger:
    """Configure and return the ScreenSense root logger."""
    logger = logging.getLogger(logger_name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.addFilter(RedactingFilter())
    handler.setFormatter(
        StructuredJsonFormatter(service_name=service_name) if json_output else KeyValueFormatter()
    )
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger scoped under the screensense namespace."""
    if name.startswith("screensense"):
        return logging.getLogger(name)
    return logging.getLogger(f"screensense.{name}")


def log_event(
    logger: logging.Logger,
    level: int,
    message: str,
    **fields: Any,
) -> None:
    """Emit a log message carrying structured extra fields."""
    logger.log(level, message, extra={"structured_fields": fields})
