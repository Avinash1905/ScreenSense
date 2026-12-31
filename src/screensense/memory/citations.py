"""Frame-level citation extraction and grounding verification."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re

from .base import MemoryEntry

_CITATION_RE = re.compile(r"\[(?:frame|f):([A-Za-z0-9._\-:/]+)\]", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "not",
        "but",
        "you",
        "your",
        "they",
        "their",
        "about",
        "into",
        "over",
        "after",
        "when",
        "where",
        "what",
        "which",
        "will",
        "would",
        "could",
        "should",
        "frame",
    }
)


def _content_tokens(text: str) -> set[str]:
    stripped = _CITATION_RE.sub(" ", text.lower())
    return {tok for tok in _TOKEN_RE.findall(stripped) if tok not in _STOPWORDS}


def extract_frame_citations(text: str) -> list[str]:
    """Return unique cited frame IDs in order of first appearance."""
    seen: set[str] = set()
    ordered: list[str] = []
    for match in _CITATION_RE.finditer(text):
        frame_id = match.group(1)
        if frame_id not in seen:
            seen.add(frame_id)
            ordered.append(frame_id)
    return ordered


@dataclass(frozen=True)
class ClaimVerification:
    """Verification outcome for a single answer sentence/claim."""

    claim_text: str
    cited_frame_ids: tuple[str, ...]
    missing_frame_ids: tuple[str, ...]
    grounding_score: float
    status: str  # "verified", "weak", "uncited", "invalid_frame"


@dataclass(frozen=True)
class CitationReport:
    """Aggregate citation verification report for a generated answer."""

    total_claims: int
    verified_claims: int
    weak_claims: int
    uncited_claims: int
    invalid_frame_refs: tuple[str, ...]
    cited_frame_ids: tuple[str, ...]
    overall_grounding: float
    claims: tuple[ClaimVerification, ...]

    @property
    def is_valid(self) -> bool:
        """True when there are no invalid frame references or unsupported weak claims."""
        return not self.invalid_frame_refs and self.weak_claims == 0


class CitationVerifier:
    """Checks answer citations against the map of available MemoryEntry objects."""

    def __init__(
        self,
        min_grounding_score: float = 0.25,
        require_citations: bool = True,
    ) -> None:
        if not 0.0 <= min_grounding_score <= 1.0:
            raise ValueError("min_grounding_score must be in [0.0, 1.0]")
        self.min_grounding_score = min_grounding_score
        self.require_citations = require_citations

    def _split_claims(self, answer: str) -> list[str]:
        parts = [seg.strip() for seg in _SENTENCE_SPLIT_RE.split(answer.strip()) if seg.strip()]
        return [part for part in parts if len(_content_tokens(part)) >= 2]

    def verify(
        self,
        answer: str,
        sources: Mapping[str, MemoryEntry],
    ) -> CitationReport:
        """Verify inline frame citations and compute lexical grounding overlap."""
        cited_global = extract_frame_citations(answer)
        missing_global = tuple(fid for fid in cited_global if fid not in sources)
        claims_raw = self._split_claims(answer)

        verified_count = 0
        weak_count = 0
        uncited_count = 0
        claim_results: list[ClaimVerification] = []
        grounding_scores: list[float] = []

        for claim in claims_raw:
            frame_ids = extract_frame_citations(claim)
            missing = tuple(fid for fid in frame_ids if fid not in sources)
            present = [fid for fid in frame_ids if fid in sources]

            if not frame_ids:
                uncited_count += 1
                status = "uncited" if self.require_citations else "verified"
                score = 0.0
                if not self.require_citations:
                    verified_count += 1
            elif missing and not present:
                weak_count += 1
                status = "invalid_frame"
                score = 0.0
            else:
                claim_tokens = _content_tokens(claim)
                evidence_tokens: set[str] = set()
                for fid in present:
                    entry = sources[fid]
                    evidence_tokens.update(
                        _content_tokens(f"{entry.window_title} {entry.app_name} {entry.text}")
                    )
                if not claim_tokens:
                    score = 1.0
                else:
                    score = len(claim_tokens & evidence_tokens) / len(claim_tokens)
                if missing:
                    status = "invalid_frame"
                    weak_count += 1
                elif score >= self.min_grounding_score:
                    status = "verified"
                    verified_count += 1
                else:
                    status = "weak"
                    weak_count += 1

            grounding_scores.append(score)
            claim_results.append(
                ClaimVerification(
                    claim_text=claim,
                    cited_frame_ids=tuple(frame_ids),
                    missing_frame_ids=missing,
                    grounding_score=round(score, 4),
                    status=status,
                )
            )

        overall = (sum(grounding_scores) / len(grounding_scores)) if grounding_scores else 1.0
        return CitationReport(
            total_claims=len(claims_raw),
            verified_claims=verified_count,
            weak_claims=weak_count,
            uncited_claims=uncited_count,
            invalid_frame_refs=missing_global,
            cited_frame_ids=tuple(cited_global),
            overall_grounding=round(overall, 4),
            claims=tuple(claim_results),
        )

    def strip_invalid_citations(
        self,
        answer: str,
        sources: Mapping[str, MemoryEntry],
    ) -> str:
        """Remove citation markers that do not resolve to known source frames."""

        def _replace(match: re.Match[str]) -> str:
            frame_id = match.group(1)
            return match.group(0) if frame_id in sources else ""

        cleaned = _CITATION_RE.sub(_replace, answer)
        return re.sub(r"[ \t]{2,}", " ", cleaned).strip()
