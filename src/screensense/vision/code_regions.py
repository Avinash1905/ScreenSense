"""Parser separating code-editor panes, terminal consoles, and prose regions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Sequence

_LINE_NO_RE = re.compile(r"^\s*(\d{1,5})\s+(.*)$")
_PROMPT_RE = re.compile(r"^\s*(?:[\w.\-]+@[\w.\-]+:[^\s$#]*\s*[$#]|PS\s+[A-Za-z]:\\[^>]*>|\$|>|>>>)\s+(.+)$")
_CODE_TOKEN_RE = re.compile(
    r"\b(def|class|import|from|return|async|await|const|let|var|function|interface|struct|fn|pub|for|while|if|elif|else)\b"
)
_LANG_PATTERNS: dict[str, tuple[str, ...]] = {
    "python": ("def ", "import ", "from ", "self.", "__init__", "elif "),
    "typescript": ("interface ", "const ", "export ", ": string", ": number", "=> {"),
    "javascript": ("function ", "console.log", "require(", "module.exports"),
    "rust": ("fn ", "let mut ", "impl ", "pub struct", "println!"),
    "go": ("func ", "package ", "fmt.", ":= "),
    "shell": ("sudo ", "grep ", "git ", "pytest ", "npm ", "pip ", "cd "),
}


class RegionKind(str, Enum):
    """Classified screen text region type."""

    CODE = "code"
    TERMINAL = "terminal"
    PROSE = "prose"


@dataclass(frozen=True)
class PositionedLine:
    """Single OCR text line with vertical position metadata."""

    text: str
    y: int
    x: int = 0
    width: int = 0
    height: int = 16


@dataclass(frozen=True)
class ParsedRegion:
    """Contiguous block of lines classified as code, terminal, or prose."""

    kind: RegionKind
    start_y: int
    end_y: int
    lines: tuple[str, ...]
    confidence: float
    language_hint: str = "unknown"
    commands: tuple[str, ...] = ()
    has_line_numbers: bool = False


def _line_code_score(line: str) -> float:
    stripped = line.strip()
    if not stripped:
        return 0.0
    score = 0.0
    if _LINE_NO_RE.match(line):
        score += 0.30
    indent = len(line) - len(line.lstrip(" "))
    if indent >= 4:
        score += 0.20
    if _CODE_TOKEN_RE.search(stripped):
        score += 0.35
    symbols = sum(1 for ch in stripped if ch in "{}[]();:=<>/*&|")
    if symbols >= 2:
        score += min(0.35, symbols * 0.08)
    if stripped.endswith((":", ";", "{", "}")):
        score += 0.20
    return min(1.0, score)


def _line_terminal_score(line: str) -> float:
    stripped = line.strip()
    if not stripped:
        return 0.0
    score = 0.0
    if _PROMPT_RE.match(line):
        score += 0.70
    if any(token in stripped for token in ("Traceback", "INFO:", "ERROR:", "WARN:", "PASSED", "FAILED")):
        score += 0.35
    if re.search(r"[/\\][\w.\-]+[/\\][\w.\-]+", stripped):
        score += 0.20
    if re.match(r"^\d{2}:\d{2}:\d{2}", stripped):
        score += 0.25
    return min(1.0, score)


def classify_line(line: str) -> tuple[RegionKind, float]:
    """Classify a single text line as code, terminal, or prose."""
    code = _line_code_score(line)
    term = _line_terminal_score(line)
    if term >= 0.50 and term >= code:
        return (RegionKind.TERMINAL, round(term, 3))
    if code >= 0.42:
        return (RegionKind.CODE, round(code, 3))
    return (RegionKind.PROSE, round(max(0.3, 1.0 - max(code, term)), 3))


def detect_language_hint(lines: Sequence[str]) -> str:
    """Infer dominant programming language from code or terminal lines."""
    joined = "\n".join(lines)
    scores: dict[str, int] = {}
    for lang, markers in _LANG_PATTERNS.items():
        scores[lang] = sum(joined.count(marker) for marker in markers)
    best_lang = max(scores, key=scores.__getitem__)
    return best_lang if scores[best_lang] > 0 else "unknown"


def extract_terminal_commands(lines: Sequence[str]) -> list[str]:
    """Extract shell commands following recognizable prompt prefixes."""
    commands: list[str] = []
    for line in lines:
        match = _PROMPT_RE.match(line)
        if match:
            cmd = match.group(1).strip()
            if cmd:
                commands.append(cmd)
    return commands


def strip_line_numbers(lines: Sequence[str]) -> tuple[list[str], bool]:
    """Remove leading gutter line numbers when consistently present."""
    if not lines:
        return ([], False)
    matches = [_LINE_NO_RE.match(line) for line in lines]
    hit_ratio = sum(1 for m in matches if m is not None) / len(lines)
    if hit_ratio < 0.6:
        return (list(lines), False)
    cleaned = [m.group(2) if m is not None else line for m, line in zip(matches, lines)]
    return (cleaned, True)


def parse_regions(lines: Sequence[PositionedLine], max_gap_px: int = 36) -> list[ParsedRegion]:
    """Segment positioned OCR lines into contiguous code, terminal, and prose regions."""
    if not lines:
        return []
    ordered = sorted(lines, key=lambda ln: (ln.y, ln.x))
    groups: list[tuple[RegionKind, list[PositionedLine], list[float]]] = []

    for line in ordered:
        kind, score = classify_line(line.text)
        if not groups:
            groups.append((kind, [line], [score]))
            continue
        prev_kind, prev_lines, prev_scores = groups[-1]
        gap = line.y - (prev_lines[-1].y + prev_lines[-1].height)
        if kind == prev_kind and gap <= max_gap_px:
            prev_lines.append(line)
            prev_scores.append(score)
        else:
            groups.append((kind, [line], [score]))

    regions: list[ParsedRegion] = []
    for kind, grp_lines, grp_scores in groups:
        raw_texts = [ln.text for ln in grp_lines]
        has_nums = False
        if kind == RegionKind.CODE:
            raw_texts, has_nums = strip_line_numbers(raw_texts)
        commands = tuple(extract_terminal_commands(raw_texts)) if kind == RegionKind.TERMINAL else ()
        lang = detect_language_hint(raw_texts) if kind in (RegionKind.CODE, RegionKind.TERMINAL) else "prose"
        confidence = sum(grp_scores) / len(grp_scores)
        regions.append(
            ParsedRegion(
                kind=kind,
                start_y=grp_lines[0].y,
                end_y=grp_lines[-1].y + grp_lines[-1].height,
                lines=tuple(raw_texts),
                confidence=round(confidence, 4),
                language_hint=lang,
                commands=commands,
                has_line_numbers=has_nums,
            )
        )
    return regions


def summarize_regions(regions: Sequence[ParsedRegion]) -> dict[str, int]:
    """Count total lines assigned to each `RegionKind`."""
    totals: dict[str, int] = {kind.value: 0 for kind in RegionKind}
    for region in regions:
        totals[region.kind.value] = totals.get(region.kind.value, 0) + len(region.lines)
    return totals
