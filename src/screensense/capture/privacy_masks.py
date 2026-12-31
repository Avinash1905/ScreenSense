"""Privacy window blocklists, rule matching, and rectangular frame masking."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import Enum

from screensense.core.models import BoundingBox, PixelBuffer, WindowInfo
from screensense.core.utils import clip_bbox


class PrivacyAction(str, Enum):
    """Action taken when a window matches a privacy rule."""

    ALLOW = "allow"
    MASK_WINDOW = "mask_window"
    DROP_FRAME = "drop_frame"


@dataclass(frozen=True, slots=True)
class PrivacyRule:
    """Rule matching application names and/or window titles."""

    rule_id: str
    action: PrivacyAction
    app_names: frozenset[str] = field(default_factory=frozenset)
    title_patterns: tuple[re.Pattern[str], ...] = ()
    description: str = ""

    @classmethod
    def from_patterns(
        cls,
        rule_id: str,
        action: PrivacyAction,
        *,
        app_names: Iterable[str] = (),
        title_regexes: Iterable[str] = (),
        description: str = "",
    ) -> PrivacyRule:
        """Build a PrivacyRule compiling case-insensitive title regexes."""
        compiled = tuple(re.compile(pat, re.IGNORECASE) for pat in title_regexes)
        apps = frozenset(name.strip().lower() for name in app_names if name.strip())
        return cls(
            rule_id=rule_id,
            action=action,
            app_names=apps,
            title_patterns=compiled,
            description=description,
        )

    def matches(self, window: WindowInfo) -> bool:
        """Return True if the rule matches the given window."""
        app_lower = window.app_name.strip().lower()
        if self.app_names and app_lower in self.app_names:
            return True
        if self.title_patterns:
            return any(pattern.search(window.title) is not None for pattern in self.title_patterns)
        return False


@dataclass(frozen=True, slots=True)
class PrivacyDecision:
    """Evaluation outcome for a set of visible windows."""

    action: PrivacyAction
    matched_rules: tuple[str, ...] = ()
    mask_regions: tuple[BoundingBox, ...] = ()
    reason: str = "allowed"

    @property
    def should_drop(self) -> bool:
        """Return True if the entire frame should be discarded."""
        return self.action is PrivacyAction.DROP_FRAME


def build_default_rules(
    *,
    blocked_apps: Iterable[str] = ("1Password", "Bitwarden", "KeePassXC"),
    blocked_patterns: Iterable[str] = (r"incognito", r"private browsing", r"password", r"secret"),
) -> list[PrivacyRule]:
    """Create the default privacy blocklist protecting password managers and private tabs."""
    return [
        PrivacyRule.from_patterns(
            "default-password-managers",
            PrivacyAction.DROP_FRAME,
            app_names=blocked_apps,
            description="Drop frames when a password manager is visible.",
        ),
        PrivacyRule.from_patterns(
            "default-sensitive-titles",
            PrivacyAction.MASK_WINDOW,
            title_regexes=blocked_patterns,
            description="Mask windows with sensitive title indicators.",
        ),
    ]


class WindowPrivacyMatcher:
    """Evaluates visible windows against ordered privacy rules."""

    def __init__(
        self,
        rules: Sequence[PrivacyRule] | None = None,
        *,
        fail_closed: bool = True,
    ) -> None:
        self._rules: list[PrivacyRule] = list(rules) if rules is not None else build_default_rules()
        self.fail_closed = fail_closed

    @property
    def rules(self) -> tuple[PrivacyRule, ...]:
        """Configured privacy rules in evaluation order."""
        return tuple(self._rules)

    def add_rule(self, rule: PrivacyRule) -> None:
        """Append a new privacy rule."""
        self._rules.append(rule)

    def evaluate_window(self, window: WindowInfo) -> PrivacyDecision:
        """Evaluate a single window against all rules."""
        if window.is_minimized:
            return PrivacyDecision(action=PrivacyAction.ALLOW, reason="minimized")
        matched: list[str] = []
        action = PrivacyAction.ALLOW
        for rule in self._rules:
            if rule.matches(window):
                matched.append(rule.rule_id)
                if rule.action is PrivacyAction.DROP_FRAME:
                    return PrivacyDecision(
                        action=PrivacyAction.DROP_FRAME,
                        matched_rules=tuple(matched),
                        reason=f"blocked by {rule.rule_id}",
                    )
                if rule.action is PrivacyAction.MASK_WINDOW:
                    action = PrivacyAction.MASK_WINDOW
        if action is PrivacyAction.MASK_WINDOW:
            return PrivacyDecision(
                action=PrivacyAction.MASK_WINDOW,
                matched_rules=tuple(matched),
                mask_regions=(window.bounds,),
                reason="masked sensitive window",
            )
        return PrivacyDecision(action=PrivacyAction.ALLOW)

    def evaluate_windows(self, windows: Sequence[WindowInfo]) -> PrivacyDecision:
        """Evaluate all visible windows and aggregate any required masks."""
        if not windows and self.fail_closed:
            return PrivacyDecision(
                action=PrivacyAction.ALLOW,
                reason="no visible windows reported",
            )
        matched_rules: list[str] = []
        masks: list[BoundingBox] = []
        for window in windows:
            decision = self.evaluate_window(window)
            matched_rules.extend(decision.matched_rules)
            if decision.should_drop:
                return PrivacyDecision(
                    action=PrivacyAction.DROP_FRAME,
                    matched_rules=tuple(dict.fromkeys(matched_rules)),
                    reason=decision.reason,
                )
            masks.extend(decision.mask_regions)
        if masks:
            return PrivacyDecision(
                action=PrivacyAction.MASK_WINDOW,
                matched_rules=tuple(dict.fromkeys(matched_rules)),
                mask_regions=tuple(masks),
                reason=f"masked {len(masks)} window(s)",
            )
        return PrivacyDecision(action=PrivacyAction.ALLOW)


def apply_rect_masks(
    buffer: PixelBuffer,
    regions: Sequence[BoundingBox],
    *,
    fill_byte: int = 0,
) -> PixelBuffer:
    """Return a new PixelBuffer with specified regions filled with a solid byte value."""
    if not regions:
        return buffer
    if not (0 <= fill_byte <= 255):
        raise ValueError("fill_byte must be in [0, 255]")
    frame_bounds = BoundingBox(x=0, y=0, width=buffer.width, height=buffer.height)
    channels = buffer.pixel_format.channels
    stride = buffer.stride if buffer.stride is not None else buffer.width * channels
    mutable = bytearray(buffer.data)
    for region in regions:
        clipped = clip_bbox(region, frame_bounds)
        if clipped is None:
            continue
        span_len = clipped.width * channels
        fill = bytes([fill_byte]) * span_len
        for row in range(clipped.y, clipped.bottom):
            start = row * stride + clipped.x * channels
            mutable[start : start + span_len] = fill
    return PixelBuffer(
        width=buffer.width,
        height=buffer.height,
        pixel_format=buffer.pixel_format,
        data=bytes(mutable),
        stride=stride,
    )
