"""Multi-frame OCR text stabilizer and flicker deduplicator."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
from typing import Iterable, Sequence

_WS_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Normalize whitespace and casing for cross-frame fuzzy comparison."""
    return _WS_RE.sub(" ", text.strip()).lower()


@dataclass(frozen=True)
class StabilizerConfig:
    """Configuration for rolling-window OCR line stabilization."""

    window_size: int = 5
    min_confirmations: int = 2
    similarity_threshold: float = 0.86
    cooldown_frames: int = 8
    max_line_length: int = 500


@dataclass(frozen=True)
class StableSnapshot:
    """Output emitted by `TextStabilizer.ingest` for a single frame."""

    frame_index: int
    newly_confirmed: tuple[str, ...]
    active_lines: tuple[str, ...]
    suppressed_duplicates: int
    dropped_flicker: int


@dataclass
class _TrackState:
    canonical: str
    normalized: str
    variants: dict[str, int] = field(default_factory=dict)
    seen_frames: list[int] = field(default_factory=list)
    last_emitted_frame: int | None = None
    last_seen_frame: int = -1

    def record(self, raw_text: str, frame_index: int) -> None:
        self.variants[raw_text] = self.variants.get(raw_text, 0) + 1
        if not self.seen_frames or self.seen_frames[-1] != frame_index:
            self.seen_frames.append(frame_index)
        self.last_seen_frame = frame_index
        self.canonical = max(self.variants.items(), key=lambda kv: (kv[1], len(kv[0])))[0]

    def count_in_window(self, min_frame: int) -> int:
        self.seen_frames = [idx for idx in self.seen_frames if idx >= min_frame]
        return len(self.seen_frames)


def _similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    if abs(len(a) - len(b)) / max(len(a), len(b)) > 0.35:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


class TextStabilizer:
    """Stabilize noisy frame-by-frame OCR output using temporal quorum."""

    def __init__(self, config: StabilizerConfig | None = None) -> None:
        self.config = config or StabilizerConfig()
        self._frame_index: int = -1
        self._tracks: list[_TrackState] = []
        self._history: deque[tuple[str, ...]] = deque(maxlen=self.config.window_size)

    def _find_track(self, norm_text: str) -> _TrackState | None:
        best_track: _TrackState | None = None
        best_score = self.config.similarity_threshold
        for track in self._tracks:
            score = _similarity(track.normalized, norm_text)
            if score >= best_score:
                best_score = score
                best_track = track
        return best_track

    def _prune_stale(self, frame_index: int) -> int:
        cutoff = frame_index - max(self.config.window_size, self.config.cooldown_frames)
        kept: list[_TrackState] = []
        dropped = 0
        for track in self._tracks:
            if track.last_seen_frame >= cutoff:
                kept.append(track)
            elif track.last_emitted_frame is None:
                dropped += 1
        self._tracks = kept
        return dropped

    def ingest(self, lines: Iterable[str]) -> StableSnapshot:
        """Process OCR lines from the next frame and emit stabilized updates."""
        self._frame_index += 1
        frame_idx = self._frame_index
        min_window_frame = max(0, frame_idx - self.config.window_size + 1)

        unique_frame_lines: list[tuple[str, str]] = []
        seen_norms: list[str] = []
        suppressed = 0

        for raw in lines:
            cleaned = _WS_RE.sub(" ", raw.strip())[: self.config.max_line_length]
            if not cleaned:
                continue
            norm = normalize_text(cleaned)
            if any(_similarity(norm, prev) >= self.config.similarity_threshold for prev in seen_norms):
                suppressed += 1
                continue
            seen_norms.append(norm)
            unique_frame_lines.append((cleaned, norm))

        newly_confirmed: list[str] = []
        active_lines: list[str] = []

        for cleaned, norm in unique_frame_lines:
            track = self._find_track(norm)
            if track is None:
                track = _TrackState(canonical=cleaned, normalized=norm)
                self._tracks.append(track)
            track.record(cleaned, frame_idx)
            count = track.count_in_window(min_window_frame)

            if count >= self.config.min_confirmations:
                active_lines.append(track.canonical)
                if (
                    track.last_emitted_frame is None
                    or frame_idx - track.last_emitted_frame >= self.config.cooldown_frames
                ):
                    newly_confirmed.append(track.canonical)
                    track.last_emitted_frame = frame_idx
                else:
                    suppressed += 1

        dropped = self._prune_stale(frame_idx)
        self._history.append(tuple(active_lines))
        return StableSnapshot(
            frame_index=frame_idx,
            newly_confirmed=tuple(newly_confirmed),
            active_lines=tuple(active_lines),
            suppressed_duplicates=suppressed,
            dropped_flicker=dropped,
        )

    def reset(self) -> None:
        """Clear accumulated tracking state."""
        self._frame_index = -1
        self._tracks.clear()
        self._history.clear()

    @property
    def recent_active_lines(self) -> tuple[str, ...]:
        """Return the most recent stabilized line snapshot."""
        return self._history[-1] if self._history else ()


def deduplicate_lines(
    lines: Sequence[str],
    similarity_threshold: float = 0.88,
) -> list[str]:
    """Order-preserving fuzzy deduplication for a flat list of OCR lines."""
    result: list[str] = []
    seen_norms: list[str] = []
    for raw in lines:
        cleaned = _WS_RE.sub(" ", raw.strip())
        if not cleaned:
            continue
        norm = normalize_text(cleaned)
        if any(_similarity(norm, prev) >= similarity_threshold for prev in seen_norms):
            continue
        seen_norms.append(norm)
        result.append(cleaned)
    return result
