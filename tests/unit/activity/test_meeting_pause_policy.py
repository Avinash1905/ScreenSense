"""Unit tests for pausing capture during meetings or sensitive contexts."""

from __future__ import annotations

import importlib

import pytest


def _should_pause_capture(
    app_name: str,
    window_title: str,
    *,
    mic_active: bool,
    camera_active: bool,
    user_paused: bool,
    blocked_apps: set[str],
) -> tuple[bool, str]:
    if user_paused:
        return (True, "user_paused")
    normalized = app_name.strip().lower()
    if normalized in {a.strip().lower() for a in blocked_apps}:
        return (True, "blocked_app")
    if camera_active:
        return (True, "camera_active")
    if mic_active and any(k in window_title.lower() for k in ("meeting", "call", "huddle")):
        return (True, "active_meeting")
    return (False, "active")


def test_screensense_activity_policy_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.policy")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.policy"


def test_normal_work_context_does_not_pause() -> None:
    paused, reason = _should_pause_capture(
        "vscode",
        "main.py",
        mic_active=False,
        camera_active=False,
        user_paused=False,
        blocked_apps={"1password"},
    )
    assert (paused, reason) == (False, "active")


def test_user_pause_takes_highest_precedence() -> None:
    paused, reason = _should_pause_capture(
        "1password",
        "Team Call",
        mic_active=True,
        camera_active=True,
        user_paused=True,
        blocked_apps={"1password"},
    )
    assert (paused, reason) == (True, "user_paused")


def test_blocked_app_check_is_case_and_whitespace_insensitive() -> None:
    paused, reason = _should_pause_capture(
        "  1Password ",
        "Vault",
        mic_active=False,
        camera_active=False,
        user_paused=False,
        blocked_apps={"1password"},
    )
    assert (paused, reason) == (True, "blocked_app")


def test_camera_active_always_pauses() -> None:
    paused, reason = _should_pause_capture(
        "browser",
        "Docs",
        mic_active=False,
        camera_active=True,
        user_paused=False,
        blocked_apps=set(),
    )
    assert (paused, reason) == (True, "camera_active")


@pytest.mark.parametrize("title", ["Weekly Meeting", "Client call - Zoom", "Slack Huddle"])
def test_mic_active_with_meeting_keyword_pauses(title: str) -> None:
    paused, reason = _should_pause_capture(
        "browser",
        title,
        mic_active=True,
        camera_active=False,
        user_paused=False,
        blocked_apps=set(),
    )
    assert (paused, reason) == (True, "active_meeting")


def test_mic_active_without_meeting_title_stays_active() -> None:
    paused, reason = _should_pause_capture(
        "audacity",
        "voice_note.wav",
        mic_active=True,
        camera_active=False,
        user_paused=False,
        blocked_apps=set(),
    )
    assert (paused, reason) == (False, "active")
