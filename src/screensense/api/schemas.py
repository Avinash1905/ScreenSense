"""API schemas with Pydantic v2 support and stdlib dataclass fallbacks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

try:  # pragma: no cover - optional dependency
    from pydantic import BaseModel, ConfigDict, Field

    PYDANTIC_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback when pydantic is absent
    BaseModel = object  # type: ignore[assignment,misc]
    ConfigDict = None  # type: ignore[assignment,misc]
    Field = None  # type: ignore[assignment,misc]
    PYDANTIC_AVAILABLE = False


def serialize_model(obj: Any) -> Dict[str, Any]:
    """Convert either a Pydantic model, dataclass, or dict to a plain dict."""
    if isinstance(obj, dict):
        return dict(obj)
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return obj.model_dump()
    if hasattr(obj, "dict") and callable(obj.dict):
        return obj.dict()
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        return obj.to_dict()
    return asdict(obj)


if PYDANTIC_AVAILABLE:  # pragma: no cover - exercised when pydantic is installed

    class _SchemaBase(BaseModel):
        model_config = ConfigDict(extra="ignore", populate_by_name=True)

        def to_dict(self) -> Dict[str, Any]:
            return self.model_dump()

    class HealthResponse(_SchemaBase):
        status: str = "ok"
        version: str = "0.1.0"
        uptime_seconds: float = 0.0
        capture_running: bool = False
        privacy_paused: bool = False
        frame_count: int = 0

    class FrameRecord(_SchemaBase):
        frame_id: str
        timestamp: float
        app_name: str
        window_title: str = ""
        ocr_text: str = ""
        diff_score: float = 0.0
        redacted: bool = False
        tags: List[str] = Field(default_factory=list)

    class TimelineResponse(_SchemaBase):
        frames: List[FrameRecord] = Field(default_factory=list)
        total: int = 0
        offset: int = 0
        limit: int = 50

    class CaptureControlRequest(_SchemaBase):
        action: str  # "start" | "stop" | "pause" | "resume" | "snapshot"
        app_name: Optional[str] = None
        window_title: Optional[str] = None
        ocr_text: Optional[str] = None

    class CaptureControlResponse(_SchemaBase):
        capture_running: bool
        privacy_paused: bool
        action: str
        frame_id: Optional[str] = None

    class SearchRequest(_SchemaBase):
        query: str
        mode: str = "hybrid"  # "bm25" | "vector" | "hybrid"
        limit: int = 20
        app_filter: Optional[str] = None
        since: Optional[float] = None
        until: Optional[float] = None

    class SearchHit(_SchemaBase):
        frame_id: str
        score: float
        app_name: str
        window_title: str = ""
        snippet: str = ""
        timestamp: float = 0.0

    class SearchResponse(_SchemaBase):
        query: str
        mode: str
        hits: List[SearchHit] = Field(default_factory=list)
        total: int = 0

    class FocusSummaryResponse(_SchemaBase):
        focus_score: float
        total_active_seconds: float
        context_switches: int
        deep_work_minutes: float
        top_apps: Dict[str, int] = Field(default_factory=dict)

    class DigestResponse(_SchemaBase):
        date: str
        summary: str
        highlights: List[str] = Field(default_factory=list)
        focus_score: float = 0.0
        frame_count: int = 0

    class RoutineSuggestion(_SchemaBase):
        routine_id: str
        name: str
        confidence: float
        steps: List[str] = Field(default_factory=list)
        enabled: bool = False

    class PrivacyRule(_SchemaBase):
        rule_id: str
        pattern: str
        action: str = "redact"  # "redact" | "block" | "allow"
        scope: str = "app"  # "app" | "title" | "ocr"
        enabled: bool = True

    class RetentionPolicyRequest(_SchemaBase):
        retention_days: int
        purge_now: bool = False

    class RetentionPolicyResponse(_SchemaBase):
        retention_days: int
        purged_frames: int = 0
        remaining_frames: int = 0

    class AuditEntry(_SchemaBase):
        entry_id: str
        timestamp: float
        actor: str
        action: str
        resource: str
        prev_hash: str
        entry_hash: str

else:

    class _SchemaBase:
        def to_dict(self) -> Dict[str, Any]:
            return asdict(self)  # type: ignore[arg-type]

    @dataclass
    class HealthResponse(_SchemaBase):  # type: ignore[no-redef]
        status: str = "ok"
        version: str = "0.1.0"
        uptime_seconds: float = 0.0
        capture_running: bool = False
        privacy_paused: bool = False
        frame_count: int = 0

    @dataclass
    class FrameRecord(_SchemaBase):  # type: ignore[no-redef]
        frame_id: str = ""
        timestamp: float = 0.0
        app_name: str = ""
        window_title: str = ""
        ocr_text: str = ""
        diff_score: float = 0.0
        redacted: bool = False
        tags: List[str] = field(default_factory=list)

    @dataclass
    class TimelineResponse(_SchemaBase):  # type: ignore[no-redef]
        frames: List[FrameRecord] = field(default_factory=list)
        total: int = 0
        offset: int = 0
        limit: int = 50

    @dataclass
    class CaptureControlRequest(_SchemaBase):  # type: ignore[no-redef]
        action: str = "status"
        app_name: Optional[str] = None
        window_title: Optional[str] = None
        ocr_text: Optional[str] = None

    @dataclass
    class CaptureControlResponse(_SchemaBase):  # type: ignore[no-redef]
        capture_running: bool = False
        privacy_paused: bool = False
        action: str = "status"
        frame_id: Optional[str] = None

    @dataclass
    class SearchRequest(_SchemaBase):  # type: ignore[no-redef]
        query: str = ""
        mode: str = "hybrid"
        limit: int = 20
        app_filter: Optional[str] = None
        since: Optional[float] = None
        until: Optional[float] = None

    @dataclass
    class SearchHit(_SchemaBase):  # type: ignore[no-redef]
        frame_id: str = ""
        score: float = 0.0
        app_name: str = ""
        window_title: str = ""
        snippet: str = ""
        timestamp: float = 0.0

    @dataclass
    class SearchResponse(_SchemaBase):  # type: ignore[no-redef]
        query: str = ""
        mode: str = "hybrid"
        hits: List[SearchHit] = field(default_factory=list)
        total: int = 0

    @dataclass
    class FocusSummaryResponse(_SchemaBase):  # type: ignore[no-redef]
        focus_score: float = 0.0
        total_active_seconds: float = 0.0
        context_switches: int = 0
        deep_work_minutes: float = 0.0
        top_apps: Dict[str, int] = field(default_factory=dict)

    @dataclass
    class DigestResponse(_SchemaBase):  # type: ignore[no-redef]
        date: str = ""
        summary: str = ""
        highlights: List[str] = field(default_factory=list)
        focus_score: float = 0.0
        frame_count: int = 0

    @dataclass
    class RoutineSuggestion(_SchemaBase):  # type: ignore[no-redef]
        routine_id: str = ""
        name: str = ""
        confidence: float = 0.0
        steps: List[str] = field(default_factory=list)
        enabled: bool = False

    @dataclass
    class PrivacyRule(_SchemaBase):  # type: ignore[no-redef]
        rule_id: str = ""
        pattern: str = ""
        action: str = "redact"
        scope: str = "app"
        enabled: bool = True

    @dataclass
    class RetentionPolicyRequest(_SchemaBase):  # type: ignore[no-redef]
        retention_days: int = 30
        purge_now: bool = False

    @dataclass
    class RetentionPolicyResponse(_SchemaBase):  # type: ignore[no-redef]
        retention_days: int = 30
        purged_frames: int = 0
        remaining_frames: int = 0

    @dataclass
    class AuditEntry(_SchemaBase):  # type: ignore[no-redef]
        entry_id: str = ""
        timestamp: float = 0.0
        actor: str = ""
        action: str = ""
        resource: str = ""
        prev_hash: str = ""
        entry_hash: str = ""


__all__ = [
    "AuditEntry",
    "CaptureControlRequest",
    "CaptureControlResponse",
    "DigestResponse",
    "FocusSummaryResponse",
    "FrameRecord",
    "HealthResponse",
    "PYDANTIC_AVAILABLE",
    "PrivacyRule",
    "RetentionPolicyRequest",
    "RetentionPolicyResponse",
    "RoutineSuggestion",
    "SearchHit",
    "SearchRequest",
    "SearchResponse",
    "TimelineResponse",
    "serialize_model",
]
