"""Token-budgeted contextual Q&A prompt packer for timeline memory."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import hashlib

from .base import MemoryEntry, MemorySearchResult

DEFAULT_SYSTEM_INSTRUCTION = (
    "Answer the user's question using only the ScreenSense timeline excerpts below. "
    "Cite supporting frames inline using [frame:<frame_id>]. "
    "If the excerpts do not contain enough evidence, state that explicitly."
)


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass(frozen=True)
class QAPackConfig:
    """Configuration for constructing grounded Q&A prompts."""

    max_prompt_tokens: int = 1800
    max_snippet_chars: int = 600
    deduplicate_frames: bool = False
    deduplicate_text: bool = True
    include_urls: bool = True
    system_instruction: str = DEFAULT_SYSTEM_INSTRUCTION

    def __post_init__(self) -> None:
        if self.max_prompt_tokens < 128:
            raise ValueError("max_prompt_tokens must be at least 128")
        if self.max_snippet_chars < 64:
            raise ValueError("max_snippet_chars must be at least 64")


@dataclass(frozen=True)
class PackedContextItem:
    """Metadata describing a single snippet included in the prompt."""

    entry_id: str
    frame_id: str
    score: float
    app_name: str
    captured_at: str
    truncated: bool
    token_estimate: int


@dataclass(frozen=True)
class PackedQAPrompt:
    """Complete packed prompt ready for downstream LLM inference."""

    question: str
    system_prompt: str
    user_prompt: str
    items: tuple[PackedContextItem, ...] = ()
    dropped_count: int = 0
    estimated_tokens: int = 0
    citation_map: dict[str, MemoryEntry] = field(default_factory=dict)

    def as_messages(self) -> list[dict[str, str]]:
        """Format prompt as standard chat message dictionaries."""
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self.user_prompt},
        ]


def _truncate_text(text: str, max_chars: int) -> tuple[str, bool]:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned, False
    cut = cleaned[: max_chars - 1].rsplit(" ", 1)[0]
    if not cut:
        cut = cleaned[: max_chars - 1]
    return f"{cut}…", True


def _format_block(item: MemorySearchResult, snippet: str, include_urls: bool) -> str:
    entry = item.entry
    header_parts = [
        f"[frame:{entry.frame_id}]",
        entry.captured_at.strftime("%Y-%m-%d %H:%M UTC"),
    ]
    if entry.app_name:
        header_parts.append(entry.app_name)
    if entry.window_title:
        header_parts.append(f'"{entry.window_title}"')
    if include_urls and entry.url:
        header_parts.append(entry.url)
    header = " | ".join(header_parts)
    return f"{header}\n{snippet}"


class QAPromptPacker:
    """Packs ranked MemorySearchResult items inside a strict token budget."""

    def __init__(self, config: QAPackConfig | None = None) -> None:
        self.config = config or QAPackConfig()

    def pack(
        self,
        question: str,
        results: Sequence[MemorySearchResult],
    ) -> PackedQAPrompt:
        """Build a grounded Q&A prompt respecting ``max_prompt_tokens``."""
        clean_question = question.strip()
        if not clean_question:
            raise ValueError("question must be non-empty")

        cfg = self.config
        system_prompt = cfg.system_instruction.strip()
        question_section = f"\n\nQuestion:\n{clean_question}\n\nAnswer with citations:"
        context_header = "Timeline Context:\n"
        base_tokens = (
            estimate_tokens(system_prompt)
            + estimate_tokens(context_header)
            + estimate_tokens(question_section)
        )
        budget = max(0, cfg.max_prompt_tokens - base_tokens)

        seen_frames: set[str] = set()
        seen_digests: set[str] = set()
        packed_blocks: list[str] = []
        packed_items: list[PackedContextItem] = []
        citation_map: dict[str, MemoryEntry] = {}
        used_tokens = 0
        dropped = 0

        for result in results:
            entry = result.entry
            if cfg.deduplicate_frames and entry.frame_id in seen_frames:
                dropped += 1
                continue

            snippet, truncated = _truncate_text(entry.text, cfg.max_snippet_chars)
            digest = hashlib.sha1(snippet.lower().encode("utf-8")).hexdigest()
            if cfg.deduplicate_text and digest in seen_digests:
                dropped += 1
                continue

            block = _format_block(result, snippet, cfg.include_urls)
            block_tokens = estimate_tokens(block) + 2

            if used_tokens + block_tokens > budget:
                remaining_chars = (budget - used_tokens - 16) * 4
                if not packed_blocks and remaining_chars >= 64:
                    short_snippet, _ = _truncate_text(entry.text, remaining_chars)
                    block = _format_block(result, short_snippet, cfg.include_urls)
                    block_tokens = estimate_tokens(block)
                    truncated = True
                else:
                    dropped += 1
                    continue

            seen_frames.add(entry.frame_id)
            seen_digests.add(digest)
            packed_blocks.append(block)
            citation_map[entry.frame_id] = entry
            used_tokens += block_tokens
            packed_items.append(
                PackedContextItem(
                    entry_id=entry.entry_id,
                    frame_id=entry.frame_id,
                    score=result.score,
                    app_name=entry.app_name,
                    captured_at=entry.captured_at.isoformat(),
                    truncated=truncated,
                    token_estimate=block_tokens,
                )
            )

        if packed_blocks:
            user_prompt = context_header + "\n\n---\n\n".join(packed_blocks) + question_section
        else:
            user_prompt = context_header + "(No matching timeline excerpts.)" + question_section

        total_tokens = estimate_tokens(system_prompt) + estimate_tokens(user_prompt)
        return PackedQAPrompt(
            question=clean_question,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            items=tuple(packed_items),
            dropped_count=dropped,
            estimated_tokens=total_tokens,
            citation_map=citation_map,
        )
