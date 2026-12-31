"""Search, focus analytics, daily digest, and routine routes."""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from screensense.api.app import ScreenSenseState
from screensense.api.schemas import (
    DigestResponse,
    FocusSummaryResponse,
    RoutineSuggestion,
    SearchHit,
    SearchRequest,
    SearchResponse,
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

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> List[str]:
    return _TOKEN_RE.findall(text.lower())


def _trigrams(text: str) -> set[str]:
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    if len(cleaned) < 3:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 3] for i in range(len(cleaned) - 2)}


def _snippet(text: str, query_tokens: List[str], width: int = 120) -> str:
    if not text:
        return ""
    lower = text.lower()
    pos = 0
    for tok in query_tokens:
        idx = lower.find(tok)
        if idx >= 0:
            pos = max(0, idx - 30)
            break
    return text[pos : pos + width].strip()


def run_search(state: ScreenSenseState, request: SearchRequest) -> Dict[str, Any]:
    """Run lexical, trigram-vector, or hybrid search over captured frames."""
    query = request.query.strip()
    mode = request.mode.strip().lower()
    if mode not in {"bm25", "vector", "hybrid"}:
        raise ValueError(f"Unsupported search mode: {request.mode!r}")

    q_tokens = _tokenize(query)
    q_trigrams = _trigrams(query)
    hits: List[SearchHit] = []

    for frame in state.frames:
        app_name = str(frame.get("app_name", ""))
        if request.app_filter and app_name.lower() != request.app_filter.lower():
            continue
        ts = float(frame.get("timestamp", 0.0))
        if request.since is not None and ts < request.since:
            continue
        if request.until is not None and ts > request.until:
            continue

        title = str(frame.get("window_title", ""))
        ocr = str(frame.get("ocr_text", ""))
        doc_text = f"{app_name} {title} {ocr}"
        d_tokens = _tokenize(doc_text)
        if not q_tokens:
            score = 0.0
        else:
            token_counts = Counter(d_tokens)
            bm25_like = sum(token_counts.get(t, 0) / (token_counts.get(t, 0) + 1.5) for t in q_tokens)
            bm25_like /= len(q_tokens)

            d_trigrams = _trigrams(doc_text)
            union = q_trigrams | d_trigrams
            vec_like = (len(q_trigrams & d_trigrams) / len(union)) if union else 0.0

            if mode == "bm25":
                score = bm25_like
            elif mode == "vector":
                score = vec_like
            else:
                score = 0.65 * bm25_like + 0.35 * vec_like

        if score > 0.0 or not q_tokens:
            hits.append(
                SearchHit(
                    frame_id=str(frame.get("frame_id", "")),
                    score=round(score, 4),
                    app_name=app_name,
                    window_title=title,
                    snippet=_snippet(ocr or title, q_tokens),
                    timestamp=ts,
                )
            )

    hits.sort(key=lambda item: (item.score, item.timestamp), reverse=True)
    limited = hits[: max(1, min(request.limit, 200))]
    return serialize_model(
        SearchResponse(query=query, mode=mode, hits=limited, total=len(hits))
    )


def compute_focus_summary(state: ScreenSenseState, *, idle_gap_seconds: float = 300.0) -> Dict[str, Any]:
    """Derive a focus score summary from captured frames."""
    frames = sorted(state.frames, key=lambda item: float(item.get("timestamp", 0.0)))
    if not frames:
        return serialize_model(
            FocusSummaryResponse(
                focus_score=0.0,
                total_active_seconds=0.0,
                context_switches=0,
                deep_work_minutes=0.0,
                top_apps={},
            )
        )

    app_counts: Counter[str] = Counter()
    context_switches = 0
    total_active = 0.0
    deep_work_seconds = 0.0
    streak_seconds = 0.0

    prev_app: Optional[str] = None
    prev_ts: Optional[float] = None
    for frame in frames:
        app = str(frame.get("app_name", "Unknown"))
        ts = float(frame.get("timestamp", 0.0))
        app_counts[app] += 1

        if prev_ts is not None:
            gap = max(0.0, ts - prev_ts)
            if gap <= idle_gap_seconds:
                total_active += gap
                if app == prev_app:
                    streak_seconds += gap
                else:
                    if streak_seconds >= 600.0:
                        deep_work_seconds += streak_seconds
                    streak_seconds = 0.0
                    context_switches += 1
            else:
                if streak_seconds >= 600.0:
                    deep_work_seconds += streak_seconds
                streak_seconds = 0.0
        prev_app = app
        prev_ts = ts

    if streak_seconds >= 600.0:
        deep_work_seconds += streak_seconds

    switch_penalty = min(60.0, context_switches * 3.5)
    base_score = 92.0 if total_active >= 600.0 else 75.0
    focus_score = round(max(0.0, min(100.0, base_score - switch_penalty)), 2)

    return serialize_model(
        FocusSummaryResponse(
            focus_score=focus_score,
            total_active_seconds=round(total_active, 2),
            context_switches=context_switches,
            deep_work_minutes=round(deep_work_seconds / 60.0, 2),
            top_apps=dict(app_counts.most_common(5)),
        )
    )


def generate_daily_digest(state: ScreenSenseState, date_str: Optional[str] = None) -> Dict[str, Any]:
    """Generate a structured summary digest for the requested ISO date."""
    target_date = date_str or dt.date.today().isoformat()
    focus = compute_focus_summary(state)
    top_apps = focus.get("top_apps", {})
    highlights: List[str] = []
    if top_apps:
        primary_app, count = next(iter(top_apps.items()))
        highlights.append(f"Primary workspace: {primary_app} ({count} captured frames)")
    if focus.get("deep_work_minutes", 0.0) > 0:
        highlights.append(f"Deep work logged: {focus['deep_work_minutes']:.1f} min")
    highlights.append(f"Context switches observed: {focus.get('context_switches', 0)}")

    summary = (
        f"Captured {len(state.frames)} frames with focus score {focus.get('focus_score', 0.0):.1f}."
        if state.frames
        else "No activity frames captured for this period yet."
    )
    return serialize_model(
        DigestResponse(
            date=target_date,
            summary=summary,
            highlights=highlights,
            focus_score=float(focus.get("focus_score", 0.0)),
            frame_count=len(state.frames),
        )
    )


def list_routines(state: ScreenSenseState) -> List[Dict[str, Any]]:
    return [serialize_model(RoutineSuggestion(**r)) for r in state.routines]


def set_routine_enabled(state: ScreenSenseState, routine_id: str, enabled: bool) -> Optional[Dict[str, Any]]:
    for routine in state.routines:
        if routine.get("routine_id") == routine_id:
            routine["enabled"] = bool(enabled)
            return serialize_model(RoutineSuggestion(**routine))
    return None


def build_router(state: ScreenSenseState) -> Any:
    if not FASTAPI_AVAILABLE:
        return None

    router = APIRouter(tags=["insights"])

    @router.post("/search")
    def post_search(payload: SearchRequest) -> Dict[str, Any]:
        try:
            return run_search(state, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/focus")
    def get_focus(idle_gap_seconds: float = Query(300.0, gt=0)) -> Dict[str, Any]:
        return compute_focus_summary(state, idle_gap_seconds=idle_gap_seconds)

    @router.get("/digest")
    def get_digest(date: Optional[str] = Query(None)) -> Dict[str, Any]:
        return generate_daily_digest(state, date_str=date)

    @router.get("/routines")
    def get_routines() -> Dict[str, Any]:
        items = list_routines(state)
        return {"routines": items, "total": len(items)}

    @router.patch("/routines/{routine_id}")
    def patch_routine(routine_id: str, enabled: bool = Query(...)) -> Dict[str, Any]:
        updated = set_routine_enabled(state, routine_id, enabled)
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Routine {routine_id!r} not found")
        return updated

    return router
