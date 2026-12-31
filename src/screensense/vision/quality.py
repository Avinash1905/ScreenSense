"""OCR token confidence scoring, noise heuristics, and quality gating."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Sequence

_REPEAT_RE = re.compile(r"(.)\1{3,}")
_VOWELS = frozenset("aeiouyAEIOUY")


class QualityDecision(str, Enum):
    """Gate verdict for an OCR span or full capture."""

    PASS = "pass"
    REVIEW = "review"
    REJECT = "reject"


@dataclass(frozen=True)
class OCRSpan:
    """Single OCR word/line span with optional engine confidence in `[0, 1]`."""

    text: str
    confidence: float
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0


@dataclass(frozen=True)
class QualityConfig:
    """Thresholds controlling OCR quality scoring and gate decisions."""

    pass_threshold: float = 0.72
    review_threshold: float = 0.48
    min_engine_confidence: float = 0.35
    min_printable_ratio: float = 0.85
    max_symbol_ratio: float = 0.45
    min_span_chars: int = 2
    max_repeat_penalty: float = 0.30


@dataclass(frozen=True)
class SpanQuality:
    """Detailed quality evaluation for an individual OCR span."""

    span: OCRSpan
    score: float
    decision: QualityDecision
    printable_ratio: float
    symbol_ratio: float
    repetition_penalty: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class FrameQualityReport:
    """Aggregated quality metrics for all OCR spans in a frame."""

    decision: QualityDecision
    overall_score: float
    total_spans: int
    passed_spans: int
    review_spans: int
    rejected_spans: int
    accepted_ratio: float
    reasons: tuple[str, ...]
    span_reports: tuple[SpanQuality, ...]


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _printable_ratio(text: str) -> float:
    if not text:
        return 0.0
    printable = sum(1 for ch in text if ch.isprintable() and ch != "\ufffd")
    return printable / len(text)


def _symbol_ratio(text: str) -> float:
    compact = [ch for ch in text if not ch.isspace()]
    if not compact:
        return 1.0
    symbols = sum(1 for ch in compact if not ch.isalnum())
    return symbols / len(compact)


def _vowel_plausibility(text: str) -> float:
    """Reward alpha words that resemble real language or plausible identifiers."""
    words = [w for w in re.split(r"[\s_./:-]+", text) if w.isalpha() and len(w) >= 4]
    if not words:
        return 0.85
    plausible = 0
    for word in words:
        has_vowel = any(ch in _VOWELS for ch in word)
        is_acronym = word.isupper() and len(word) <= 6
        if has_vowel or is_acronym:
            plausible += 1
    return plausible / len(words)


def _repetition_penalty(text: str, max_penalty: float) -> float:
    hits = len(_REPEAT_RE.findall(text))
    if hits == 0:
        return 0.0
    return min(max_penalty, hits * 0.14)


def score_span(span: OCRSpan, config: QualityConfig | None = None) -> SpanQuality:
    """Score a single OCR span across engine confidence and lexical cleanliness."""
    cfg = config or QualityConfig()
    text = span.text.strip()
    reasons: list[str] = []

    if len(text) < cfg.min_span_chars:
        return SpanQuality(span, 0.0, QualityDecision.REJECT, 0.0, 1.0, 0.0, ("too_short",))

    eng = _clamp01(span.confidence)
    printable = _printable_ratio(text)
    sym_ratio = _symbol_ratio(text)
    lexical = _vowel_plausibility(text)
    rep_pen = _repetition_penalty(text, cfg.max_repeat_penalty)

    if eng < cfg.min_engine_confidence:
        reasons.append("low_engine_confidence")
    if printable < cfg.min_printable_ratio:
        reasons.append("non_printable_characters")
    if sym_ratio > cfg.max_symbol_ratio:
        reasons.append("excessive_symbols")
    if lexical < 0.5:
        reasons.append("implausible_alpha_tokens")
    if rep_pen > 0.0:
        reasons.append("repeated_character_noise")

    score = (
        0.48 * eng
        + 0.22 * printable
        + 0.15 * max(0.0, 1.0 - sym_ratio)
        + 0.15 * lexical
        - rep_pen
    )
    score = round(_clamp01(score), 4)

    if score >= cfg.pass_threshold and eng >= cfg.min_engine_confidence:
        decision = QualityDecision.PASS
    elif score >= cfg.review_threshold:
        decision = QualityDecision.REVIEW
    else:
        decision = QualityDecision.REJECT

    if not reasons:
        reasons.append("clean_span")
    return SpanQuality(
        span=span,
        score=score,
        decision=decision,
        printable_ratio=round(printable, 4),
        symbol_ratio=round(sym_ratio, 4),
        repetition_penalty=round(rep_pen, 4),
        reasons=tuple(reasons),
    )


def evaluate_frame_ocr(
    spans: Sequence[OCRSpan],
    config: QualityConfig | None = None,
) -> FrameQualityReport:
    """Evaluate all OCR spans in a frame and return a gate verdict."""
    cfg = config or QualityConfig()
    if not spans:
        return FrameQualityReport(
            decision=QualityDecision.REJECT,
            overall_score=0.0,
            total_spans=0,
            passed_spans=0,
            review_spans=0,
            rejected_spans=0,
            accepted_ratio=0.0,
            reasons=("no_ocr_spans",),
            span_reports=(),
        )

    reports = tuple(score_span(span, cfg) for span in spans)
    passed = sum(1 for r in reports if r.decision == QualityDecision.PASS)
    review = sum(1 for r in reports if r.decision == QualityDecision.REVIEW)
    rejected = sum(1 for r in reports if r.decision == QualityDecision.REJECT)
    total = len(reports)

    weights = [max(1, len(r.span.text.strip())) for r in reports]
    overall = sum(r.score * w for r, w in zip(reports, weights)) / sum(weights)
    accepted_ratio = (passed + 0.5 * review) / total

    reasons: list[str] = []
    if overall >= cfg.pass_threshold and accepted_ratio >= 0.70:
        decision = QualityDecision.PASS
        reasons.append("frame_quality_ok")
    elif overall >= cfg.review_threshold:
        decision = QualityDecision.REVIEW
        reasons.append("mixed_span_quality")
    else:
        decision = QualityDecision.REJECT
        reasons.append("low_overall_ocr_quality")

    if rejected > total * 0.4:
        reasons.append("high_rejection_rate")

    return FrameQualityReport(
        decision=decision,
        overall_score=round(overall, 4),
        total_spans=total,
        passed_spans=passed,
        review_spans=review,
        rejected_spans=rejected,
        accepted_ratio=round(accepted_ratio, 4),
        reasons=tuple(reasons),
        span_reports=reports,
    )


def filter_clean_spans(
    spans: Sequence[OCRSpan],
    config: QualityConfig | None = None,
    allow_review: bool = False,
) -> list[OCRSpan]:
    """Return only spans meeting the configured quality gate."""
    allowed = {QualityDecision.PASS}
    if allow_review:
        allowed.add(QualityDecision.REVIEW)
    return [r.span for r in (score_span(s, config) for s in spans) if r.decision in allowed]
