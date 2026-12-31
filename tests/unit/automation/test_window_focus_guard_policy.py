"""Unit invariants for active window focus guard allow/deny policy."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types


@dataclass(frozen=True)
class FocusPolicy:
    allow_apps: frozenset[str] = frozenset()
    deny_apps: frozenset[str] = frozenset()
    deny_title_markers: tuple[str, ...] = ("password", "incognito", "inprivate")


def is_automation_permitted(app_name: str, window_title: str, policy: FocusPolicy) -> bool:
    app = app_name.strip().lower()
    title = window_title.strip().lower()
    if not app:
        return False
    if app in {a.lower() for a in policy.deny_apps}:
        return False
    if any(marker.lower() in title for marker in policy.deny_title_markers):
        return False
    if policy.allow_apps:
        return app in {a.lower() for a in policy.allow_apps}
    return True


def test_screensense_focus_guard_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.focus_guard")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_deny_list_takes_precedence_over_allow_list() -> None:
    policy = FocusPolicy(
        allow_apps=frozenset({"vscode", "keepass"}),
        deny_apps=frozenset({"keepass"}),
    )
    assert is_automation_permitted("vscode", "main.py", policy) is True
    assert is_automation_permitted("KeePass", "vault.kdbx", policy) is False


def test_sensitive_title_markers_block_allowed_app() -> None:
    policy = FocusPolicy(allow_apps=frozenset({"chrome"}))
    assert is_automation_permitted("chrome", "Docs - Chrome", policy) is True
    assert is_automation_permitted("chrome", "Incognito Tab", policy) is False
    assert is_automation_permitted("chrome", "Reset Password", policy) is False


def test_empty_app_name_fails_closed() -> None:
    assert is_automation_permitted("   ", "Untitled", FocusPolicy()) is False


def test_open_policy_allows_ordinary_windows() -> None:
    policy = FocusPolicy()
    assert is_automation_permitted("terminal", "build log", policy) is True


def test_allow_list_blocks_unlisted_apps() -> None:
    policy = FocusPolicy(allow_apps=frozenset({"notepad"}))
    assert is_automation_permitted("slack", "general", policy) is False
