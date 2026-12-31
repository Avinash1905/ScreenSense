"""OCR adapter with Tesseract-style TSV and hOCR output parsing."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from screensense.core.exceptions import OcrError
from screensense.core.models import BoundingBox, OcrToken, PixelBuffer
from screensense.vision.base import BaseVisionProcessor, VisionContext

_HOCR_WORD_RE = re.compile(
    r"<span[^>]*class=['\"][^'\"]*ocrx_word[^'\"]*['\"][^>]*title=['\"]([^'\"]+)['\"][^>]*>(.*?)</span>",
    re.IGNORECASE | re.DOTALL,
)
_BBOX_RE = re.compile(r"bbox\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)")
_CONF_RE = re.compile(r"x_wconf\s+(\d+(?:\.\d+)?)")
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True, slots=True)
class OcrConfig:
    """Configuration controlling OCR language and token confidence filtering."""

    language: str = "eng"
    min_confidence: float = 0.55
    strip_empty_tokens: bool = True

    def __post_init__(self) -> None:
        if not self.language.strip():
            raise ValueError("language cannot be empty")
        if not (0.0 <= self.min_confidence <= 1.0):
            raise ValueError("min_confidence must be in [0.0, 1.0]")


@dataclass(frozen=True, slots=True)
class OcrPage:
    """Aggregated OCR tokens and reconstructed text for a single frame."""

    tokens: tuple[OcrToken, ...]
    language: str
    mean_confidence: float
    raw_format: str = "tokens"
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        """Reconstruct readable text preserving line breaks across tokens."""
        if not self.tokens:
            return ""
        lines: dict[tuple[int, int], list[str]] = {}
        for tok in self.tokens:
            lines.setdefault((tok.block_index, tok.line_index), []).append(tok.text)
        return "\n".join(" ".join(words) for _, words in sorted(lines.items()))


def _build_page(
    tokens: list[OcrToken],
    *,
    language: str,
    min_confidence: float,
    raw_format: str,
) -> OcrPage:
    filtered = [tok for tok in tokens if tok.confidence >= min_confidence and tok.text.strip()]
    mean_conf = (
        sum(tok.confidence for tok in filtered) / len(filtered) if filtered else 0.0
    )
    return OcrPage(
        tokens=tuple(filtered),
        language=language,
        mean_confidence=round(mean_conf, 4),
        raw_format=raw_format,
        metadata={"raw_token_count": len(tokens), "kept_token_count": len(filtered)},
    )


def parse_tsv_output(
    tsv_text: str,
    *,
    language: str = "eng",
    min_confidence: float = 0.0,
) -> OcrPage:
    """Parse Tesseract-compatible TSV OCR output into an OcrPage."""
    lines = [line for line in tsv_text.splitlines() if line.strip()]
    if not lines:
        return _build_page([], language=language, min_confidence=min_confidence, raw_format="tsv")

    headers = lines[0].split("\t")
    required = {"left", "top", "width", "height", "conf", "text"}
    if not required.issubset(headers):
        raise OcrError(
            "TSV OCR output is missing required columns",
            context={"missing": sorted(required - set(headers))},
        )
    col_idx = {name: i for i, name in enumerate(headers)}
    tokens: list[OcrToken] = []

    for row in lines[1:]:
        parts = row.split("\t")
        if len(parts) < len(headers):
            continue
        text = parts[col_idx["text"]].strip()
        if not text:
            continue
        try:
            raw_conf = float(parts[col_idx["conf"]])
            if raw_conf < 0.0:
                continue
            conf = min(1.0, raw_conf / 100.0 if raw_conf > 1.0 else raw_conf)
            bounds = BoundingBox(
                x=int(parts[col_idx["left"]]),
                y=int(parts[col_idx["top"]]),
                width=max(0, int(parts[col_idx["width"]])),
                height=max(0, int(parts[col_idx["height"]])),
            )
            block_idx = int(parts[col_idx["block_num"]]) if "block_num" in col_idx else 0
            line_idx = int(parts[col_idx["line_num"]]) if "line_num" in col_idx else 0
        except ValueError as exc:
            raise OcrError("Failed to parse TSV OCR token row", context={"row": row}) from exc
        tokens.append(
            OcrToken(
                text=text,
                bounds=bounds,
                confidence=conf,
                line_index=line_idx,
                block_index=block_idx,
            )
        )
    return _build_page(tokens, language=language, min_confidence=min_confidence, raw_format="tsv")


def parse_hocr_output(
    hocr_text: str,
    *,
    language: str = "eng",
    min_confidence: float = 0.0,
) -> OcrPage:
    """Parse hOCR XHTML word spans into an OcrPage."""
    tokens: list[OcrToken] = []
    for index, match in enumerate(_HOCR_WORD_RE.finditer(hocr_text)):
        title_attr, inner_html = match.group(1), match.group(2)
        cleaned = html.unescape(_TAG_STRIP_RE.sub("", inner_html)).strip()
        if not cleaned:
            continue
        bbox_match = _BBOX_RE.search(title_attr)
        if bbox_match is None:
            continue
        x1, y1, x2, y2 = (int(bbox_match.group(i)) for i in range(1, 5))
        conf_match = _CONF_RE.search(title_attr)
        raw_conf = float(conf_match.group(1)) if conf_match else 100.0
        conf = max(0.0, min(1.0, raw_conf / 100.0 if raw_conf > 1.0 else raw_conf))
        tokens.append(
            OcrToken(
                text=cleaned,
                bounds=BoundingBox(x=x1, y=y1, width=max(0, x2 - x1), height=max(0, y2 - y1)),
                confidence=conf,
                line_index=0,
                block_index=index // 20,
            )
        )
    return _build_page(tokens, language=language, min_confidence=min_confidence, raw_format="hocr")


@runtime_checkable
class OcrEngine(Protocol):
    """Protocol implemented by pluggable OCR backends."""

    def recognize(self, buffer: PixelBuffer, *, language: str) -> str:
        """Execute OCR on a PixelBuffer and return raw TSV or hOCR text."""
        ...


class StaticOcrEngine:
    """Deterministic stub-free OCR engine returning a configured TSV/hOCR payload."""

    def __init__(self, payload: str) -> None:
        self._payload = payload

    def recognize(self, buffer: PixelBuffer, *, language: str) -> str:
        """Return the configured payload regardless of pixel contents."""
        _ = (buffer, language)
        return self._payload


class OcrAdapter(BaseVisionProcessor[OcrPage]):
    """Vision pipeline adapter delegating recognition to an OcrEngine and parsing output."""

    def __init__(
        self,
        engine: OcrEngine,
        config: OcrConfig | None = None,
        *,
        output_format: str = "tsv",
    ) -> None:
        super().__init__(name="ocr_adapter")
        if output_format not in {"tsv", "hocr"}:
            raise ValueError("output_format must be 'tsv' or 'hocr'")
        self.engine = engine
        self.config = config or OcrConfig()
        self.output_format = output_format

    def recognize_page(self, buffer: PixelBuffer) -> OcrPage:
        """Run the underlying OCR engine and parse its structured output."""
        raw = self.engine.recognize(buffer, language=self.config.language)
        if self.output_format == "hocr":
            return parse_hocr_output(
                raw,
                language=self.config.language,
                min_confidence=self.config.min_confidence,
            )
        return parse_tsv_output(
            raw,
            language=self.config.language,
            min_confidence=self.config.min_confidence,
        )

    def _run(self, context: VisionContext) -> tuple[OcrPage, dict[str, Any]]:
        source = context.get_artifact("preprocessed_gray", context.frame.pixels)
        page = self.recognize_page(source)
        context.set_artifact("ocr_page", page)
        return page, {
            "token_count": len(page.tokens),
            "mean_confidence": page.mean_confidence,
            "format": self.output_format,
        }
