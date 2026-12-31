"""Typed settings and environment configuration loader for ScreenSense."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, replace
from typing import Any

ENV_PREFIX = "SCREENSENSE_"


def _parse_bool(raw: str, key: str) -> bool:
    """Parse a boolean string strictly."""
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean for {key}: {raw!r}")


def _parse_int(raw: str, key: str) -> int:
    """Parse an integer string with contextual error reporting."""
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {key}: {raw!r}") from exc


def _parse_float(raw: str, key: str) -> float:
    """Parse a floating-point string with contextual error reporting."""
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid float for {key}: {raw!r}") from exc


def _parse_tuple(raw: str) -> tuple[str, ...]:
    """Parse a comma-separated list into a tuple of non-empty strings."""
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _get_env(env: Mapping[str, str], name: str, default: str | None = None) -> str | None:
    """Fetch a prefixed environment variable if present."""
    return env.get(f"{ENV_PREFIX}{name}", default)


@dataclass(frozen=True, slots=True)
class CaptureSettings:
    """Configuration controlling screen frame capture behavior."""

    target_fps: float = 1.0
    min_fps: float = 0.2
    max_fps: float = 5.0
    ring_buffer_frames: int = 120
    ring_buffer_max_bytes: int = 256 * 1024 * 1024
    dedup_hamming_threshold: int = 4
    include_cursor: bool = True

    def validate(self) -> None:
        """Validate numeric ranges for capture settings."""
        if not (0.0 < self.min_fps <= self.target_fps <= self.max_fps):
            raise ValueError("FPS bounds must satisfy 0 < min_fps <= target_fps <= max_fps")
        if self.ring_buffer_frames <= 0:
            raise ValueError("ring_buffer_frames must be positive")
        if self.ring_buffer_max_bytes <= 0:
            raise ValueError("ring_buffer_max_bytes must be positive")
        if self.dedup_hamming_threshold < 0:
            raise ValueError("dedup_hamming_threshold cannot be negative")


@dataclass(frozen=True, slots=True)
class PrivacySettings:
    """Configuration controlling privacy redaction and window filtering."""

    enabled: bool = True
    blocked_apps: tuple[str, ...] = ("1Password", "Bitwarden", "KeePassXC")
    blocked_title_patterns: tuple[str, ...] = ("incognito", "private browsing", "password")
    default_blur_radius: int = 6
    fail_closed: bool = True

    def validate(self) -> None:
        """Validate privacy policy parameters."""
        if self.default_blur_radius < 1:
            raise ValueError("default_blur_radius must be >= 1")


@dataclass(frozen=True, slots=True)
class VisionSettings:
    """Configuration for preprocessing, diffing, layout, and OCR."""

    diff_threshold: int = 18
    dirty_block_size: int = 16
    min_dirty_ratio: float = 0.01
    contrast_factor: float = 1.2
    ocr_language: str = "eng"
    ocr_min_confidence: float = 0.55

    def validate(self) -> None:
        """Validate vision pipeline parameters."""
        if not (0 <= self.diff_threshold <= 255):
            raise ValueError("diff_threshold must be between 0 and 255")
        if self.dirty_block_size < 1:
            raise ValueError("dirty_block_size must be >= 1")
        if not (0.0 <= self.min_dirty_ratio <= 1.0):
            raise ValueError("min_dirty_ratio must be in [0.0, 1.0]")
        if self.contrast_factor <= 0.0:
            raise ValueError("contrast_factor must be > 0.0")
        if not (0.0 <= self.ocr_min_confidence <= 1.0):
            raise ValueError("ocr_min_confidence must be in [0.0, 1.0]")


@dataclass(frozen=True, slots=True)
class StorageSettings:
    """Configuration for metadata ledger and retention policies."""

    retention_ttl_seconds: int = 3600
    max_total_bytes: int = 1024 * 1024 * 1024
    max_frame_count: int = 10000
    default_codec: str = "png"

    def validate(self) -> None:
        """Validate storage and retention bounds."""
        if self.retention_ttl_seconds <= 0:
            raise ValueError("retention_ttl_seconds must be positive")
        if self.max_total_bytes <= 0:
            raise ValueError("max_total_bytes must be positive")
        if self.max_frame_count <= 0:
            raise ValueError("max_frame_count must be positive")
        if not self.default_codec.strip():
            raise ValueError("default_codec cannot be empty")


@dataclass(frozen=True, slots=True)
class TelemetrySettings:
    """Configuration for structured logging and telemetry export."""

    log_level: str = "INFO"
    json_logs: bool = True
    metrics_enabled: bool = True
    service_name: str = "screensense"

    def validate(self) -> None:
        """Validate telemetry settings."""
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.log_level.upper() not in valid_levels:
            raise ValueError(f"log_level must be one of {sorted(valid_levels)}")
        if not self.service_name.strip():
            raise ValueError("service_name cannot be empty")


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Top-level typed configuration bundle for ScreenSense."""

    environment: str = "development"
    capture: CaptureSettings = field(default_factory=CaptureSettings)
    privacy: PrivacySettings = field(default_factory=PrivacySettings)
    vision: VisionSettings = field(default_factory=VisionSettings)
    storage: StorageSettings = field(default_factory=StorageSettings)
    telemetry: TelemetrySettings = field(default_factory=TelemetrySettings)

    def validate(self) -> AppSettings:
        """Validate all nested configuration sections and return self."""
        if not self.environment.strip():
            raise ValueError("environment cannot be empty")
        self.capture.validate()
        self.privacy.validate()
        self.vision.validate()
        self.storage.validate()
        self.telemetry.validate()
        return self

    def to_dict(self) -> dict[str, Any]:
        """Serialize settings into a JSON-friendly nested dictionary."""
        return asdict(self)

    def with_overrides(self, **kwargs: Any) -> AppSettings:
        """Return a validated copy with top-level field overrides applied."""
        return replace(self, **kwargs).validate()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AppSettings:
        """Build and validate AppSettings from environment variables."""
        source = os.environ if env is None else env
        capture = CaptureSettings(
            target_fps=_parse_float(_get_env(source, "CAPTURE_TARGET_FPS", "1.0") or "1.0", "CAPTURE_TARGET_FPS"),
            min_fps=_parse_float(_get_env(source, "CAPTURE_MIN_FPS", "0.2") or "0.2", "CAPTURE_MIN_FPS"),
            max_fps=_parse_float(_get_env(source, "CAPTURE_MAX_FPS", "5.0") or "5.0", "CAPTURE_MAX_FPS"),
            ring_buffer_frames=_parse_int(_get_env(source, "RING_BUFFER_FRAMES", "120") or "120", "RING_BUFFER_FRAMES"),
            ring_buffer_max_bytes=_parse_int(_get_env(source, "RING_BUFFER_MAX_BYTES", str(256 * 1024 * 1024)) or "268435456", "RING_BUFFER_MAX_BYTES"),
            dedup_hamming_threshold=_parse_int(_get_env(source, "DEDUP_THRESHOLD", "4") or "4", "DEDUP_THRESHOLD"),
            include_cursor=_parse_bool(_get_env(source, "INCLUDE_CURSOR", "true") or "true", "INCLUDE_CURSOR"),
        )
        blocked_apps_raw = _get_env(source, "PRIVACY_BLOCKED_APPS")
        blocked_patterns_raw = _get_env(source, "PRIVACY_BLOCKED_PATTERNS")
        privacy = PrivacySettings(
            enabled=_parse_bool(_get_env(source, "PRIVACY_ENABLED", "true") or "true", "PRIVACY_ENABLED"),
            blocked_apps=_parse_tuple(blocked_apps_raw) if blocked_apps_raw is not None else PrivacySettings.blocked_apps,
            blocked_title_patterns=_parse_tuple(blocked_patterns_raw) if blocked_patterns_raw is not None else PrivacySettings.blocked_title_patterns,
            default_blur_radius=_parse_int(_get_env(source, "PRIVACY_BLUR_RADIUS", "6") or "6", "PRIVACY_BLUR_RADIUS"),
            fail_closed=_parse_bool(_get_env(source, "PRIVACY_FAIL_CLOSED", "true") or "true", "PRIVACY_FAIL_CLOSED"),
        )
        vision = VisionSettings(
            diff_threshold=_parse_int(_get_env(source, "VISION_DIFF_THRESHOLD", "18") or "18", "VISION_DIFF_THRESHOLD"),
            dirty_block_size=_parse_int(_get_env(source, "VISION_DIRTY_BLOCK_SIZE", "16") or "16", "VISION_DIRTY_BLOCK_SIZE"),
            min_dirty_ratio=_parse_float(_get_env(source, "VISION_MIN_DIRTY_RATIO", "0.01") or "0.01", "VISION_MIN_DIRTY_RATIO"),
            contrast_factor=_parse_float(_get_env(source, "VISION_CONTRAST_FACTOR", "1.2") or "1.2", "VISION_CONTRAST_FACTOR"),
            ocr_language=(_get_env(source, "OCR_LANGUAGE", "eng") or "eng").strip(),
            ocr_min_confidence=_parse_float(_get_env(source, "OCR_MIN_CONFIDENCE", "0.55") or "0.55", "OCR_MIN_CONFIDENCE"),
        )
        storage = StorageSettings(
            retention_ttl_seconds=_parse_int(_get_env(source, "RETENTION_TTL_SECONDS", "3600") or "3600", "RETENTION_TTL_SECONDS"),
            max_total_bytes=_parse_int(_get_env(source, "STORAGE_MAX_BYTES", str(1024 * 1024 * 1024)) or "1073741824", "STORAGE_MAX_BYTES"),
            max_frame_count=_parse_int(_get_env(source, "STORAGE_MAX_FRAMES", "10000") or "10000", "STORAGE_MAX_FRAMES"),
            default_codec=(_get_env(source, "STORAGE_CODEC", "png") or "png").strip(),
        )
        telemetry = TelemetrySettings(
            log_level=(_get_env(source, "LOG_LEVEL", "INFO") or "INFO").upper(),
            json_logs=_parse_bool(_get_env(source, "JSON_LOGS", "true") or "true", "JSON_LOGS"),
            metrics_enabled=_parse_bool(_get_env(source, "METRICS_ENABLED", "true") or "true", "METRICS_ENABLED"),
            service_name=(_get_env(source, "SERVICE_NAME", "screensense") or "screensense").strip(),
        )
        environment = (_get_env(source, "ENV", "development") or "development").strip()
        return cls(
            environment=environment,
            capture=capture,
            privacy=privacy,
            vision=vision,
            storage=storage,
            telemetry=telemetry,
        ).validate()
