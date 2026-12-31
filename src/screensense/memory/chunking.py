"""OCR text normalization and sliding-window chunking utilities."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
import unicodedata

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SOFT_HYPHEN_RE = re.compile(r"\u00ad")
_HYPHEN_WRAP_RE = re.compile(r"([A-Za-z0-9])-\s*\n\s*([A-Za-z0-9])")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_INLINE_SPACE_RE = re.compile(r"[ \t\f\v]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"\S+")


@dataclass(frozen=True)
class ChunkConfig:
    """Configuration controlling OCR snippet chunking behavior."""

    max_chars: int = 480
    overlap_chars: int = 80
    min_chunk_chars: int = 24
    respect_sentences: bool = True
    deduplicate: bool = True

    def __post_init__(self) -> None:
        if self.max_chars < 16:
            raise ValueError("max_chars must be at least 16")
        if self.overlap_chars < 0 or self.overlap_chars >= self.max_chars:
            raise ValueError("overlap_chars must satisfy 0 <= overlap_chars < max_chars")
        if self.min_chunk_chars < 0 or self.min_chunk_chars > self.max_chars:
            raise ValueError("min_chunk_chars must satisfy 0 <= min_chunk_chars <= max_chars")


@dataclass(frozen=True)
class TextChunk:
    """Single normalized chunk produced from an OCR frame text."""

    chunk_index: int
    text: str
    start_char: int
    end_char: int
    digest: str
    token_estimate: int


def normalize_ocr_text(raw_text: str) -> str:
    """Clean and normalize noisy OCR output into stable UTF-8 text.

    Applies NFKC normalization, strips control characters and soft hyphens,
    repairs hyphenated line breaks, and collapses redundant whitespace.
    """
    if not raw_text:
        return ""
    text = unicodedata.normalize("NFKC", raw_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _SOFT_HYPHEN_RE.sub("", text)
    text = _CONTROL_CHARS_RE.sub("", text)
    text = _HYPHEN_WRAP_RE.sub(r"\1\2", text)
    lines = [_INLINE_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    normalized = "\n".join(lines)
    normalized = _MULTI_NEWLINE_RE.sub("\n\n", normalized)
    return normalized.strip()


def compute_chunk_digest(text: str) -> str:
    """Return a short deterministic SHA-256 digest of normalized chunk text."""
    canonical = _INLINE_SPACE_RE.sub(" ", text.lower()).strip()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _split_long_segment(segment: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split a segment exceeding max_chars along word boundaries when possible."""
    words = _WORD_RE.findall(segment)
    if not words:
        return []
    pieces: list[str] = []
    current: list[str] = []
    current_len = 0

    for word in words:
        if len(word) > max_chars:
            if current:
                pieces.append(" ".join(current))
                current = []
                current_len = 0
            step = max(1, max_chars - overlap_chars)
            for idx in range(0, len(word), step):
                pieces.append(word[idx : idx + max_chars])
            continue

        added = len(word) + (1 if current else 0)
        if current and current_len + added > max_chars:
            pieces.append(" ".join(current))
            if overlap_chars > 0:
                tail: list[str] = []
                tail_len = 0
                for prev in reversed(current):
                    extra = len(prev) + (1 if tail else 0)
                    if tail and tail_len + extra > overlap_chars:
                        break
                    tail.append(prev)
                    tail_len += extra
                current = list(reversed(tail))
                current_len = sum(len(w) for w in current) + max(0, len(current) - 1)
            else:
                current = []
                current_len = 0
        current.append(word)
        current_len += len(word) + (1 if len(current) > 1 else 0)

    if current:
        pieces.append(" ".join(current))
    return pieces


def _segment_text(normalized: str, config: ChunkConfig) -> list[str]:
    """Break normalized text into paragraph or sentence segments."""
    paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
    segments: list[str] = []
    for paragraph in paragraphs:
        single_line = paragraph.replace("\n", " ")
        if config.respect_sentences and len(single_line) > config.max_chars:
            for sentence in _SENTENCE_SPLIT_RE.split(single_line):
                sentence = sentence.strip()
                if sentence:
                    segments.append(sentence)
        else:
            segments.append(single_line)
    return segments


class OCRChunker:
    """Normalizes raw OCR strings and emits overlapping TextChunk objects."""

    def __init__(self, config: ChunkConfig | None = None) -> None:
        self.config = config or ChunkConfig()

    def chunk(self, raw_text: str) -> list[TextChunk]:
        """Normalize and split raw OCR text into ordered chunks."""
        normalized = normalize_ocr_text(raw_text)
        if not normalized:
            return []

        segments = _segment_text(normalized, self.config)
        raw_chunks = self._pack_segments(segments)
        return self._finalize_chunks(normalized, raw_chunks)

    def _pack_segments(self, segments: list[str]) -> list[str]:
        cfg = self.config
        packed: list[str] = []
        buffer = ""

        for segment in segments:
            if len(segment) > cfg.max_chars:
                if buffer:
                    packed.append(buffer)
                    buffer = ""
                packed.extend(_split_long_segment(segment, cfg.max_chars, cfg.overlap_chars))
                continue

            candidate = f"{buffer} {segment}".strip() if buffer else segment
            if len(candidate) <= cfg.max_chars:
                buffer = candidate
            else:
                if buffer:
                    packed.append(buffer)
                    overlap = buffer[-cfg.overlap_chars :].lstrip() if cfg.overlap_chars else ""
                    merged = f"{overlap} {segment}".strip() if overlap else segment
                    if len(merged) <= cfg.max_chars:
                        buffer = merged
                    else:
                        buffer = segment
                else:
                    buffer = segment

        if buffer:
            packed.append(buffer)
        return packed

    def _finalize_chunks(self, source: str, raw_chunks: list[str]) -> list[TextChunk]:
        cfg = self.config
        seen: set[str] = set()
        results: list[TextChunk] = []
        cursor = 0

        for text in raw_chunks:
            cleaned = text.strip()
            if len(cleaned) < cfg.min_chunk_chars and len(raw_chunks) > 1:
                continue
            digest = compute_chunk_digest(cleaned)
            if cfg.deduplicate and digest in seen:
                continue
            seen.add(digest)

            probe = cleaned[: min(24, len(cleaned))]
            found = source.find(probe, cursor)
            if found == -1:
                found = max(0, source.find(probe))
            end_pos = min(len(source), found + len(cleaned))
            cursor = max(cursor, found)

            results.append(
                TextChunk(
                    chunk_index=len(results),
                    text=cleaned,
                    start_char=found,
                    end_char=end_pos,
                    digest=digest,
                    token_estimate=len(_WORD_RE.findall(cleaned)),
                )
            )
        return results
