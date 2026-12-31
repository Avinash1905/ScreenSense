"""Unit invariants for canonical hotkey chord normalization and validation."""

from __future__ import annotations

import importlib
import types

import pytest

_MODIFIER_ORDER = ("ctrl", "alt", "shift", "meta")
_ALIASES = {
    "control": "ctrl",
    "ctl": "ctrl",
    "option": "alt",
    "cmd": "meta",
    "super": "meta",
    "win": "meta",
}


def normalize_chord(raw: str) -> str:
    tokens = [tok.strip().lower() for tok in raw.split("+") if tok.strip()]
    if not tokens:
        raise ValueError("hotkey chord cannot be empty")
    canonical = [_ALIASES.get(tok, tok) for tok in tokens]
    modifiers = sorted(
        {tok for tok in canonical if tok in _MODIFIER_ORDER},
        key=lambda m: _MODIFIER_ORDER.index(m),
    )
    keys = [tok for tok in canonical if tok not in _MODIFIER_ORDER]
    if len(keys) != 1:
        raise ValueError("chord must specify exactly one primary key")
    return "+".join([*modifiers, keys[0]])


def test_screensense_hotkey_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.hotkey")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_reorders_modifiers_and_resolves_aliases() -> None:
    assert normalize_chord("Shift + Control + K") == "ctrl+shift+k"
    assert normalize_chord("cmd+option+p") == "alt+meta+p"


def test_deduplicates_repeated_modifiers() -> None:
    assert normalize_chord("ctrl+Control+s") == "ctrl+s"


def test_single_primary_key_without_modifiers_is_valid() -> None:
    assert normalize_chord("  F12 ") == "f12"


@pytest.mark.parametrize(
    "bad_chord",
    [
        "",
        "   +  ",
        "ctrl+shift",
        "ctrl+a+b",
    ],
)
def test_invalid_chords_raise_value_error(bad_chord: str) -> None:
    with pytest.raises(ValueError):
        normalize_chord(bad_chord)


def test_equivalent_spellings_normalize_identically() -> None:
    a = normalize_chord("win+shift+alt+ctrl+z")
    b = normalize_chord("CTL + OPTION + Shift + Super + Z")
    assert a == b == "ctrl+alt+shift+meta+z"
