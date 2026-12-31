"""Timeline and capture control routes with pure-Python service functions."""

from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any, Dict, List, Optional

from screensense.api.app import ScreenSenseState
from screensense.api.schemas import (
    CaptureControlRequest,
    CaptureControlResponse,
    FrameRecord,
    TimelineResponse,
    serialize_model,
)

try:  # pragma: no cover - optional dependency
    from fastapi import APIRouter, HTTPException, Query

    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover
    APIRouter = None  # type: ignore[assignment,misc]
    HTTPException = Exception  # type: ignore[assignment,misc]
    Query = None  # type: ignore[assignment,misc]
    FASTAPI_AVAILABLE = False

VALID_CAPTURE_ACTIONS = frozenset({"start", "stop", "pause", "resume", "snapshot"})


def _append_audit(state: ScreenSenseState, actor: str, action: str, resource: str) -> None:
    prev_hash = state.audit_log[-1]["entry_hash"] if state.audit_log else "0" * 64
    ts = time.time()
    payload = f"{prev_hash}|{ts:.6f}|{actor}|{action}|{resource}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    state.audit_log.append(
        {
            "entry_id": uuid.uuid4().hex[:12],
            "timestamp": ts,
            "actor": actor,
            "action": action,
            "resource": resource,
            "prev_hash": prev_hash,
            "entry_hash": digest,
        }
    )


def list_timeline_frames(
    state: ScreenSenseState,
    *,
    offset: int = 0,
    limit: int = 50,
    app_name: Optional[str] = None,
    since: Optional[float] = None,
    until: Optional[float] = None,
) -> Dict[str, Any]:
    """Return filtered and paginated timeline frames sorted newest first."""
    safe_offset = max(0, offset)
    safe_limit = min(max(1, limit), 500)

    filtered: List[Dict[str, Any]] = []
    for frame in state.frames:
        if app_name and frame.get("app_name", "").lower() != app_name.lower():
            continue
        ts = float(frame.get("timestamp", 0.0))
        if since is not None and ts < since:
            continue
        if until is not None and ts > until:
            continue
        filtered.append(frame)

    filtered.sort(key=lambda item: float(item.get("timestamp", 0.0)), reverse=True)
    page = filtered[safe_offset : safe_offset + safe_limit]
    records = [FrameRecord(**{k: v for k, v in item.items() if k in {
        "frame_id", "timestamp", "app_name", "window_title", "ocr_text", "diff_score", "redacted", "tags"
    }}) for item in page]
    return serialize_model(
        TimelineResponse(frames=records, total=len(filtered), offset=safe_offset, limit=safe_limit)
    )


def get_frame_by_id(state: ScreenSenseState, frame_id: str) -> Optional[Dict[str, Any]]:
    for frame in state.frames:
        if frame.get("frame_id") == frame_id:
            return dict(frame)
    return None


def delete_frame_by_id(state: ScreenSenseState, frame_id: str, actor: str = "api") -> bool:
    for idx, frame in enumerate(state.frames):
        if frame.get("frame_id") == frame_id:
            state.frames.pop(idx)
            _append_audit(state, actor, "frame.delete", frame_id)
            return True
    return False


def control_capture(
    state: ScreenSenseState,
    request: CaptureControlRequest,
    actor: str = "api",
) -> Dict[str, Any]:
    """Apply a capture lifecycle transition or record a manual snapshot."""
    action = request.action.strip().lower()
    if action not in VALID_CAPTURE_ACTIONS:
        raise ValueError(f"Unsupported capture action: {request.action!r}")

    frame_id: Optional[str] = None
    if action == "start":
        state.capture_running = True
        state.privacy_paused = False
    elif action == "stop":
        state.capture_running = False
    elif action == "pause":
        state.privacy_paused = True
    elif action == "resume":
        state.privacy_paused = False
    elif action == "snapshot":
        if state.privacy_paused:
            raise RuntimeError("Cannot capture snapshot while privacy pause is active.")
        frame_id = uuid.uuid4().hex[:16]
        state.frames.append(
            {
                "frame_id": frame_id,
                "timestamp": time.time(),
                "app_name": request.app_name or "Unknown",
                "window_title": request.window_title or "",
                "ocr_text": request.ocr_text or "",
                "diff_score": 1.0,
                "redacted": False,
                "tags": ["snapshot"],
            }
        )

    _append_audit(state, actor, f"capture.{action}", frame_id or "capture-loop")
    return serialize_model(
        CaptureControlResponse(
            capture_running=state.capture_running,
            privacy_paused=state.privacy_paused,
            action=action,
            frame_id=frame_id,
        )
    )


def build_router(state: ScreenSenseState) -> Any:
    """Build and return a FastAPI APIRouter for timeline and capture endpoints."""
    if not FASTAPI_AVAILABLE:
        return None

    router = APIRouter(tags=["timeline", "capture"])

    @router.get("/timeline")
    def get_timeline(
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=500),
        app_name: Optional[str] = Query(None),
        since: Optional[float] = Query(None),
        until: Optional[float] = Query(None),
    ) -> Dict[str, Any]:
        return list_timeline_frames(
            state,
            offset=offset,
            limit=limit,
            app_name=app_name,
            since=since,
            until=until,
        )

    @router.get("/frames/{frame_id}")
    def get_frame(frame_id: str) -> Dict[str, Any]:
        frame = get_frame_by_id(state, frame_id)
        if frame is None:
            raise HTTPException(status_code=404, detail=f"Frame {frame_id!r} not found")
        return frame

    @router.delete("/frames/{frame_id}")
    def remove_frame(frame_id: str) -> Dict[str, Any]:
        deleted = delete_frame_by_id(state, frame_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Frame {frame_id!r} not found")
        return {"deleted": True, "frame_id": frame_id}

    @router.post("/capture/control")
    def post_capture_control(payload: CaptureControlRequest) -> Dict[str, Any]:
        try:
            return control_capture(state, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return router
