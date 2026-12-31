"""Browser URL/domain normalization and productivity category mapping."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence
from urllib.parse import urlparse


@dataclass(frozen=True)
class DomainMatch:
    """Resolved category metadata for a browser URL or hostname."""

    domain: str
    root_domain: str
    category: str
    is_productive: bool
    is_distraction: bool
    source: str


_MULTIPART_TLDS = frozenset({"co.uk", "org.uk", "com.au", "co.jp", "co.in", "com.br", "gov.uk"})

DEFAULT_DOMAIN_CATEGORIES: dict[str, tuple[str, bool, bool]] = {
    # Engineering & coding
    "github.com": ("coding", True, False),
    "gitlab.com": ("coding", True, False),
    "bitbucket.org": ("coding", True, False),
    "stackoverflow.com": ("coding", True, False),
    "stackexchange.com": ("coding", True, False),
    "pypi.org": ("coding", True, False),
    "npmjs.com": ("coding", True, False),
    "crates.io": ("coding", True, False),
    "localhost": ("coding", True, False),
    "127.0.0.1": ("coding", True, False),
    "replit.com": ("coding", True, False),
    "codesandbox.io": ("coding", True, False),
    # Docs & knowledge
    "docs.python.org": ("documentation", True, False),
    "developer.mozilla.org": ("documentation", True, False),
    "arxiv.org": ("documentation", True, False),
    "wikipedia.org": ("documentation", True, False),
    "notion.so": ("documentation", True, False),
    "confluence.atlassian.com": ("documentation", True, False),
    "docs.google.com": ("documentation", True, False),
    "readthedocs.io": ("documentation", True, False),
    # Planning & product
    "linear.app": ("planning", True, False),
    "atlassian.net": ("planning", True, False),
    "trello.com": ("planning", True, False),
    "asana.com": ("planning", True, False),
    "calendar.google.com": ("planning", True, False),
    # Design
    "figma.com": ("design", True, False),
    "canva.com": ("design", True, False),
    "miro.com": ("design", True, False),
    # Cloud & ops
    "console.aws.amazon.com": ("terminal", True, False),
    "console.cloud.google.com": ("terminal", True, False),
    "portal.azure.com": ("terminal", True, False),
    "vercel.com": ("terminal", True, False),
    "netlify.com": ("terminal", True, False),
    # Meetings & comms
    "meet.google.com": ("meeting", True, False),
    "zoom.us": ("meeting", True, False),
    "teams.microsoft.com": ("meeting", True, False),
    "mail.google.com": ("communication", True, False),
    "outlook.office.com": ("communication", True, False),
    "slack.com": ("communication", True, False),
    # Social & distractions
    "twitter.com": ("social", False, True),
    "x.com": ("social", False, True),
    "reddit.com": ("social", False, True),
    "instagram.com": ("social", False, True),
    "facebook.com": ("social", False, True),
    "tiktok.com": ("social", False, True),
    "linkedin.com": ("social", False, False),
    "news.ycombinator.com": ("browsing", False, True),
    # Media & streaming
    "youtube.com": ("media", False, True),
    "youtu.be": ("media", False, True),
    "netflix.com": ("media", False, True),
    "twitch.tv": ("media", False, True),
    "spotify.com": ("media", False, False),
    # Shopping
    "amazon.com": ("browsing", False, True),
    "ebay.com": ("browsing", False, True),
}


def extract_domain(url_or_host: str) -> str:
    """Normalize a URL or raw hostname to a lowercase host without `www.`."""
    raw = url_or_host.strip()
    if not raw:
        return ""
    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlparse(candidate)
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def extract_root_domain(domain: str) -> str:
    """Return the registrable root domain (e.g. `docs.github.com` -> `github.com`)."""
    clean = extract_domain(domain)
    if not clean or clean in ("localhost", "127.0.0.1"):
        return clean
    parts = clean.split(".")
    if len(parts) <= 2:
        return clean
    tail2 = ".".join(parts[-2:])
    if tail2 in _MULTIPART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return tail2


class DomainCategoryMapper:
    """Resolve browser domains into semantic work/distraction categories."""

    def __init__(
        self,
        overrides: Mapping[str, tuple[str, bool, bool]] | None = None,
    ) -> None:
        self._rules: dict[str, tuple[str, bool, bool]] = dict(DEFAULT_DOMAIN_CATEGORIES)
        if overrides:
            for key, val in overrides.items():
                self._rules[extract_domain(key)] = val

    def register(self, domain: str, category: str, is_productive: bool, is_distraction: bool = False) -> None:
        """Add or replace a domain mapping rule."""
        norm = extract_domain(domain)
        if not norm:
            raise ValueError("domain must be non-empty")
        self._rules[norm] = (category, is_productive, is_distraction)

    def lookup(self, url_or_host: str) -> DomainMatch:
        """Match exact host, parent subdomains, or root domain against configured rules."""
        host = extract_domain(url_or_host)
        root = extract_root_domain(host)
        if not host:
            return DomainMatch("", "", "browsing", False, False, "empty")

        if host in self._rules:
            cat, prod, dist = self._rules[host]
            return DomainMatch(host, root, cat, prod, dist, "exact")

        parts = host.split(".")
        for idx in range(1, len(parts)):
            suffix = ".".join(parts[idx:])
            if suffix in self._rules:
                cat, prod, dist = self._rules[suffix]
                return DomainMatch(host, root, cat, prod, dist, "subdomain")

        if any(token in host for token in ("docs.", "wiki.", "dev.", "api.", "git.")):
            return DomainMatch(host, root, "documentation", True, False, "heuristic")
        if host.endswith(".internal") or host.endswith(".local"):
            return DomainMatch(host, root, "coding", True, False, "heuristic")
        return DomainMatch(host, root, "browsing", False, False, "fallback")

    def summarize_domains(self, visits: Sequence[tuple[str, float]]) -> dict[str, float]:
        """Aggregate visit durations (seconds) grouped by mapped category."""
        totals: dict[str, float] = {}
        for url, seconds in visits:
            if seconds <= 0:
                continue
            cat = self.lookup(url).category
            totals[cat] = round(totals.get(cat, 0.0) + seconds, 2)
        return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))
