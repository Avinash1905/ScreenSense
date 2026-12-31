"""PII detection and redaction for ScreenSense captured OCR snippets."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import hashlib
import re
from typing import Literal

RedactionMode = Literal["placeholder", "mask", "hash"]


def passes_luhn(value: str) -> bool:
    """Validate a candidate payment card number using the Luhn checksum."""
    digits = [int(ch) for ch in value if ch.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        if idx % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _is_valid_ipv4(value: str) -> bool:
    parts = value.split(".")
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(part) <= 255 for part in parts)
    except ValueError:
        return False


@dataclass(frozen=True)
class RedactionRule:
    """Pattern rule identifying a single category of sensitive data."""

    category: str
    pattern: re.Pattern[str]
    validator: Callable[[str], bool] | None = None
    priority: int = 100


@dataclass(frozen=True)
class RedactionFinding:
    """Location and metadata for a single redacted span."""

    category: str
    start: int
    end: int
    replacement: str


@dataclass(frozen=True)
class RedactionResult:
    """Output returned by PIIRedactor.redact()."""

    redacted_text: str
    findings: tuple[RedactionFinding, ...] = ()
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def has_redactions(self) -> bool:
        return bool(self.findings)

    @property
    def total_redactions(self) -> int:
        return len(self.findings)


def default_pii_rules() -> tuple[RedactionRule, ...]:
    """Return built-in PII and secret detection rules ordered by priority."""
    return (
        RedactionRule(
            category="api_key",
            pattern=re.compile(
                r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{24,}|AKIA[0-9A-Z]{16})\b"
            ),
            priority=10,
        ),
        RedactionRule(
            category="bearer_token",
            pattern=re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"),
            priority=15,
        ),
        RedactionRule(
            category="email",
            pattern=re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
            priority=20,
        ),
        RedactionRule(
            category="credit_card",
            pattern=re.compile(r"\b(?:\d[ \-]*?){13,19}\b"),
            validator=passes_luhn,
            priority=30,
        ),
        RedactionRule(
            category="ssn",
            pattern=re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"),
            priority=35,
        ),
        RedactionRule(
            category="phone",
            pattern=re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?!\w)"),
            priority=40,
        ),
        RedactionRule(
            category="ipv4",
            pattern=re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
            validator=_is_valid_ipv4,
            priority=50,
        ),
    )


class PIIRedactor:
    """Detects and redacts sensitive entities from OCR text strings."""

    def __init__(
        self,
        rules: Sequence[RedactionRule] | None = None,
        mode: RedactionMode = "placeholder",
        enabled_categories: Sequence[str] | None = None,
        salt: str = "screensense",
    ) -> None:
        if mode not in ("placeholder", "mask", "hash"):
            raise ValueError(f"Unsupported redaction mode: {mode}")
        selected = list(rules if rules is not None else default_pii_rules())
        if enabled_categories is not None:
            allowed = {c.lower() for c in enabled_categories}
            selected = [rule for rule in selected if rule.category.lower() in allowed]
        selected.sort(key=lambda rule: rule.priority)
        self.rules = tuple(selected)
        self.mode: RedactionMode = mode
        self._salt = salt

    def _format_replacement(self, category: str, raw: str) -> str:
        tag = category.upper()
        if self.mode == "placeholder":
            return f"[REDACTED:{tag}]"
        if self.mode == "hash":
            digest = hashlib.sha256(f"{self._salt}:{category}:{raw}".encode("utf-8")).hexdigest()[:8]
            return f"[{tag}:{digest}]"
        visible = raw[-4:] if len(raw) > 6 else ""
        masked_len = max(4, len(raw) - len(visible))
        return ("*" * masked_len) + visible

    def detect(self, text: str) -> list[tuple[int, int, str, str]]:
        """Return non-overlapping validated matches as (start, end, category, value)."""
        if not text:
            return []
        candidates: list[tuple[int, int, int, str, str]] = []
        for rule in self.rules:
            for match in rule.pattern.finditer(text):
                value = match.group(0)
                if rule.validator is not None and not rule.validator(value):
                    continue
                candidates.append((match.start(), match.end(), rule.priority, rule.category, value))

        candidates.sort(key=lambda item: (item[0], item[2], -(item[1] - item[0])))
        accepted: list[tuple[int, int, str, str]] = []
        last_end = -1
        for start, end, _prio, category, value in candidates:
            if start < last_end:
                continue
            accepted.append((start, end, category, value))
            last_end = end
        return accepted

    def redact(self, text: str) -> RedactionResult:
        """Redact all detected PII spans in ``text`` and return audit details."""
        spans = self.detect(text)
        if not spans:
            return RedactionResult(redacted_text=text)

        output_parts: list[str] = []
        findings: list[RedactionFinding] = []
        counts: Counter[str] = Counter()
        cursor = 0

        for start, end, category, value in spans:
            output_parts.append(text[cursor:start])
            replacement = self._format_replacement(category, value)
            output_parts.append(replacement)
            findings.append(
                RedactionFinding(
                    category=category,
                    start=start,
                    end=end,
                    replacement=replacement,
                )
            )
            counts[category] += 1
            cursor = end

        output_parts.append(text[cursor:])
        return RedactionResult(
            redacted_text="".join(output_parts),
            findings=tuple(findings),
            counts=dict(counts),
        )
