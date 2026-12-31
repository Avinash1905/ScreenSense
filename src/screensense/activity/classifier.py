"""Rule-based active-window title and application classifier."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Sequence


@dataclass(frozen=True)
class ClassificationRule:
    """Regex/keyword rule mapping an app or title to an activity category."""

    name: str
    category: str
    is_productive: bool
    app_patterns: tuple[str, ...] = ()
    title_patterns: tuple[str, ...] = ()
    priority: int = 50
    confidence: float = 0.85


@dataclass(frozen=True)
class WindowClassification:
    """Result returned by `WindowClassifier.classify`."""

    category: str
    is_productive: bool
    confidence: float
    matched_rule: str
    app_name: str
    title_excerpt: str
    is_meeting: bool = False


DEFAULT_RULES: tuple[ClassificationRule, ...] = (
    ClassificationRule(
        name="lock_screen",
        category="idle",
        is_productive=False,
        app_patterns=(r"lockapp", r"logonui", r"screensaver"),
        title_patterns=(r"lock screen", r"windows default lock", r"screen saver"),
        priority=100,
        confidence=0.98,
    ),
    ClassificationRule(
        name="video_meeting",
        category="meeting",
        is_productive=True,
        app_patterns=(r"zoom", r"microsoft teams", r"teams", r"webex", r"whereby"),
        title_patterns=(r"meet\.google\.com", r"zoom meeting", r"huddle", r"call with", r"standup"),
        priority=95,
        confidence=0.94,
    ),
    ClassificationRule(
        name="ide_coding",
        category="coding",
        is_productive=True,
        app_patterns=(r"code", r"vscode", r"cursor", r"pycharm", r"intellij", r"webstorm", r"neovim", r"nvim", r"sublime"),
        title_patterns=(r"\.(py|ts|tsx|js|jsx|rs|go|java|cpp|h|sql|yaml|yml|json)\b", r"visual studio code"),
        priority=85,
        confidence=0.92,
    ),
    ClassificationRule(
        name="terminal_shell",
        category="terminal",
        is_productive=True,
        app_patterns=(r"powershell", r"windowsterminal", r"terminal", r"iterm", r"alacritty", r"kitty", r"cmd\.exe", r"bash", r"zsh"),
        title_patterns=(r"pytest", r"git ", r"ssh ", r"docker ", r"kubectl"),
        priority=84,
        confidence=0.91,
    ),
    ClassificationRule(
        name="design_tools",
        category="design",
        is_productive=True,
        app_patterns=(r"figma", r"sketch", r"photoshop", r"illustrator", r"blender", r"canva"),
        title_patterns=(r"figma", r"wireframe", r"mockup"),
        priority=80,
        confidence=0.90,
    ),
    ClassificationRule(
        name="planning_tracker",
        category="planning",
        is_productive=True,
        app_patterns=(r"linear", r"jira", r"asana", r"trello", r"clickup"),
        title_patterns=(r"sprint", r"backlog", r"kanban", r"jira", r"linear", r"pull request", r"issue #"),
        priority=76,
        confidence=0.86,
    ),
    ClassificationRule(
        name="docs_and_notes",
        category="documentation",
        is_productive=True,
        app_patterns=(r"notion", r"obsidian", r"word", r"libreoffice", r"typora", r"acrobat"),
        title_patterns=(r"docs\.google", r"confluence", r"readme", r"\.md\b", r"documentation", r"api reference"),
        priority=74,
        confidence=0.85,
    ),
    ClassificationRule(
        name="team_communication",
        category="communication",
        is_productive=True,
        app_patterns=(r"slack", r"outlook", r"thunderbird", r"mail", r"discord"),
        title_patterns=(r"gmail", r"inbox", r"slack", r"direct message"),
        priority=70,
        confidence=0.82,
    ),
    ClassificationRule(
        name="social_feeds",
        category="social",
        is_productive=False,
        title_patterns=(r"twitter", r"\bx\.com\b", r"reddit", r"instagram", r"facebook", r"tiktok", r"linkedin feed"),
        priority=65,
        confidence=0.88,
    ),
    ClassificationRule(
        name="entertainment_media",
        category="media",
        is_productive=False,
        app_patterns=(r"spotify", r"vlc", r"netflix", r"twitch"),
        title_patterns=(r"youtube", r"netflix", r"twitch", r"hulu", r"prime video"),
        priority=64,
        confidence=0.87,
    ),
    ClassificationRule(
        name="general_browser",
        category="browsing",
        is_productive=False,
        app_patterns=(r"chrome", r"firefox", r"edge", r"safari", r"brave", r"arc"),
        priority=20,
        confidence=0.55,
    ),
)


class _CompiledRule:
    def __init__(self, rule: ClassificationRule) -> None:
        self.rule = rule
        self.app_res = tuple(re.compile(p, re.IGNORECASE) for p in rule.app_patterns)
        self.title_res = tuple(re.compile(p, re.IGNORECASE) for p in rule.title_patterns)

    def match_score(self, app_name: str, window_title: str) -> float:
        app_hit = any(rx.search(app_name) for rx in self.app_res) if app_name else False
        title_hit = any(rx.search(window_title) for rx in self.title_res) if window_title else False
        if not app_hit and not title_hit:
            return 0.0
        if app_hit and title_hit:
            return min(0.99, self.rule.confidence + 0.06)
        if title_hit:
            return self.rule.confidence
        return max(0.45, self.rule.confidence - 0.05)


class WindowClassifier:
    """Classify `(app_name, window_title)` pairs using prioritized regex rules."""

    def __init__(self, rules: Sequence[ClassificationRule] = DEFAULT_RULES) -> None:
        sorted_rules = sorted(rules, key=lambda r: r.priority, reverse=True)
        self._compiled = [_CompiledRule(rule) for rule in sorted_rules]

    def add_rule(self, rule: ClassificationRule) -> None:
        """Insert a custom rule and keep priority ordering intact."""
        self._compiled.append(_CompiledRule(rule))
        self._compiled.sort(key=lambda item: item.rule.priority, reverse=True)

    def classify(self, app_name: str, window_title: str = "") -> WindowClassification:
        """Return the highest-priority matching classification for a window."""
        clean_app = app_name.strip()
        clean_title = window_title.strip()
        excerpt = clean_title[:100]

        for entry in self._compiled:
            score = entry.match_score(clean_app, clean_title)
            if score > 0.0:
                rule = entry.rule
                return WindowClassification(
                    category=rule.category,
                    is_productive=rule.is_productive,
                    confidence=round(score, 4),
                    matched_rule=rule.name,
                    app_name=clean_app,
                    title_excerpt=excerpt,
                    is_meeting=rule.category == "meeting",
                )

        return WindowClassification(
            category="other",
            is_productive=False,
            confidence=0.25,
            matched_rule="fallback",
            app_name=clean_app,
            title_excerpt=excerpt,
            is_meeting=False,
        )

    def classify_batch(self, windows: Iterable[tuple[str, str]]) -> list[WindowClassification]:
        """Classify an iterable of `(app_name, window_title)` tuples."""
        return [self.classify(app, title) for app, title in windows]
