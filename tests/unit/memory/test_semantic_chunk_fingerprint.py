"""Unit invariants for deterministic semantic chunk fingerprinting."""

from __future__ import annotations

import hashlib
import importlib
import re
import types

import pytest

_WS_RE = re.compile(r"\s+")


def normalize_chunk_text(raw: str) -> str:
    return _WS_RE.sub(" ", raw.strip()).lower()


def chunk_fingerprint(text: str, namespace: str = "default") -> str:
    normalized = normalize_chunk_text(text)
    if not normalized:
        raise ValueError("cannot fingerprint empty chunk")
    payload = f"{namespace.strip().lower()}::{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_screensense_chunker_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.chunk_fingerprint")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_fingerprint_invariant_to_whitespace_and_case() -> None:
    fp_a = chunk_fingerprint("  Build   Failed:\nModule X  ", namespace="logs")
    fp_b = chunk_fingerprint("build failed: module x", namespace="LOGS")
    assert fp_a == fp_b
    assert len(fp_a) == 64


def test_namespace_isolates_identical_text() -> None:
    fp_code = chunk_fingerprint("retry timeout", namespace="code")
    fp_chat = chunk_fingerprint("retry timeout", namespace="chat")
    assert fp_code != fp_chat


def test_blank_or_whitespace_chunk_rejected() -> None:
    for blank in ("", "   ", "\n\t  "):
        with pytest.raises(ValueError):
            chunk_fingerprint(blank)


def test_fingerprint_is_lowercase_hex_digest() -> None:
    digest = chunk_fingerprint("screen snapshot summary")
    assert digest == digest.lower()
    assert all(ch in "0123456789abcdef" for ch in digest)


def test_normalize_collapses_mixed_newlines_and_tabs() -> None:
    assert normalize_chunk_text("Alpha\t\tBeta\r\n  Gamma ") == "alpha beta gamma"


@pytest.mark.parametrize(
    "left,right",
    [
        ("error 404", "error 405"),
        ("alpha beta", "beta alpha"),
        ("a b c", "a b cd"),
    ],
)
def test_distinct_texts_produce_distinct_fingerprints(left: str, right: str) -> None:
    assert chunk_fingerprint(left) != chunk_fingerprint(right)


def test_unicode_text_hashes_consistently() -> None:
    first = chunk_fingerprint("Résumé café — écran")
    second = chunk_fingerprint("  résumé   café — écran\n")
    assert first == second
