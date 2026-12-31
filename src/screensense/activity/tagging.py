"""Heuristic project and repository auto-tagging from activity context."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Sequence

_REPO_URL_RE = re.compile(r"(?:github|gitlab|bitbucket)\.(?:com|org)/[\w.\-]+/([\w.\-]+)", re.IGNORECASE)
_IDE_SPLIT_RE = re.compile(r"\s+[-—–]\s+")
_BRANCH_RE = re.compile(r"\b(?:feat|fix|chore|refactor|docs)/([\w.\-]+)", re.IGNORECASE)


@dataclass(frozen=True)
class ProjectProfile:
    """Signal catalog representing a tracked workspace or project."""

    name: str
    aliases: tuple[str, ...] = ()
    path_fragments: tuple[str, ...] = ()
    repo_slugs: tuple[str, ...] = ()
    url_keywords: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class TagContext:
    """Observed metadata passed into the project auto-tagger."""

    window_title: str = ""
    file_path: str = ""
    url: str = ""
    app_name: str = ""
    ocr_excerpt: str = ""


@dataclass(frozen=True)
class ProjectTag:
    """Matched project prediction with confidence and evidence signals."""

    project: str
    confidence: float
    source: str
    matched_signals: tuple[str, ...]


def _contains_ci(haystack: str, needle: str) -> bool:
    return bool(needle) and needle.lower() in haystack.lower()


def _infer_unregistered_slug(context: TagContext) -> str:
    """Best-effort project name guess when no registered profile matches."""
    if context.url:
        match = _REPO_URL_RE.search(context.url)
        if match:
            return match.group(1).removesuffix(".git")

    if context.file_path:
        norm = context.file_path.replace("\\", "/")
        parts = [p for p in norm.split("/") if p]
        for marker in ("repos", "projects", "workspace", "src", "code", "dev"):
            if marker in parts:
                idx = parts.index(marker)
                if idx + 1 < len(parts):
                    candidate = parts[idx + 1]
                    if "." not in candidate:
                        return candidate

    if context.window_title:
        segments = _IDE_SPLIT_RE.split(context.window_title.strip())
        if len(segments) >= 2:
            middle = segments[-2].strip()
            if 2 <= len(middle) <= 40 and " " not in middle:
                return middle
    return ""


class ProjectAutoTagger:
    """Infer active project names using weighted multi-signal matching."""

    def __init__(self, profiles: Sequence[ProjectProfile] = (), min_confidence: float = 0.40) -> None:
        self._profiles: list[ProjectProfile] = list(profiles)
        self.min_confidence = min_confidence

    def add_profile(self, profile: ProjectProfile) -> None:
        self._profiles = [p for p in self._profiles if p.name != profile.name]
        self._profiles.append(profile)

    def _score_profile(self, profile: ProjectProfile, context: TagContext) -> ProjectTag | None:
        score = 0.0
        signals: list[str] = []

        if any(_contains_ci(context.file_path, frag) for frag in profile.path_fragments):
            score += 0.50
            signals.append("file_path")
        if any(_contains_ci(context.url, slug) for slug in profile.repo_slugs):
            score += 0.48
            signals.append("repo_url")
        if any(_contains_ci(context.url, kw) for kw in profile.url_keywords):
            score += 0.25
            signals.append("url_keyword")

        all_names = (profile.name, *profile.aliases)
        if any(_contains_ci(context.window_title, alias) for alias in all_names):
            score += 0.40
            signals.append("window_title")
        if any(_contains_ci(context.file_path, alias) for alias in all_names):
            score += 0.20
            signals.append("path_alias")
        if any(_contains_ci(context.ocr_excerpt, kw) for kw in profile.keywords):
            score += 0.18
            signals.append("ocr_keyword")

        branch_match = _BRANCH_RE.search(context.window_title)
        if branch_match and any(_contains_ci(branch_match.group(1), alias) for alias in all_names):
            score += 0.15
            signals.append("branch_hint")

        if score <= 0.0:
            return None
        return ProjectTag(
            project=profile.name,
            confidence=round(min(0.99, score), 4),
            source="profile",
            matched_signals=tuple(signals),
        )

    def rank(self, context: TagContext) -> list[ProjectTag]:
        """Return all matching registered project profiles ranked by confidence."""
        matches = [
            tag
            for profile in self._profiles
            if (tag := self._score_profile(profile, context)) is not None and tag.confidence >= self.min_confidence
        ]
        matches.sort(key=lambda t: (-t.confidence, -len(t.matched_signals), t.project))
        return matches

    def tag(self, context: TagContext, allow_fallback: bool = True) -> ProjectTag:
        """Return the top inferred project tag or an unregistered fallback."""
        ranked = self.rank(context)
        if ranked:
            return ranked[0]
        if allow_fallback:
            slug = _infer_unregistered_slug(context)
            if slug:
                return ProjectTag(slug, 0.38, "heuristic_slug", ("fallback_inference",))
        return ProjectTag("unassigned", 0.0, "none", ())

    def tag_batch(self, contexts: Sequence[TagContext]) -> list[ProjectTag]:
        """Tag an ordered sequence of `TagContext` observations."""
        return [self.tag(ctx) for ctx in contexts]
