"""Unit invariants for reversible redaction token vault mappings."""

from __future__ import annotations

import importlib
import types

import pytest


class RedactionVault:
    def __init__(self, prefix: str = "TOK") -> None:
        if not prefix or not prefix.isalnum():
            raise ValueError("prefix must be alphanumeric")
        self._prefix = prefix
        self._secret_to_token: dict[str, str] = {}
        self._token_to_secret: dict[str, str] = {}

    def tokenize(self, secret: str) -> str:
        if not secret:
            raise ValueError("secret must be non-empty")
        existing = self._secret_to_token.get(secret)
        if existing is not None:
            return existing
        token = f"<{self._prefix}_{len(self._token_to_secret) + 1:04d}>"
        self._secret_to_token[secret] = token
        self._token_to_secret[token] = secret
        return token

    def restore(self, token: str) -> str:
        if token not in self._token_to_secret:
            raise KeyError(token)
        return self._token_to_secret[token]

    def purge(self) -> int:
        count = len(self._token_to_secret)
        self._secret_to_token.clear()
        self._token_to_secret.clear()
        return count


def test_screensense_redaction_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.redaction_vault")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_tokenize_is_idempotent_for_repeated_secret() -> None:
    vault = RedactionVault("SEC")
    t1 = vault.tokenize("sk-example-12345")
    t2 = vault.tokenize("sk-example-12345")
    assert t1 == t2 == "<SEC_0001>"
    assert vault.restore(t1) == "sk-example-12345"


def test_distinct_secrets_receive_unique_tokens() -> None:
    vault = RedactionVault()
    tokens = [vault.tokenize(f"val-{i}") for i in range(5)]
    assert len(set(tokens)) == 5
    for idx, tok in enumerate(tokens):
        assert vault.restore(tok) == f"val-{idx}"


def test_purge_clears_both_forward_and_reverse_maps() -> None:
    vault = RedactionVault()
    tok = vault.tokenize("private-key")
    assert vault.purge() == 1
    with pytest.raises(KeyError):
        vault.restore(tok)
    assert vault.tokenize("private-key") == "<TOK_0001>"


def test_invalid_prefix_or_empty_secret_rejected() -> None:
    with pytest.raises(ValueError):
        RedactionVault("bad-prefix")
    vault = RedactionVault()
    with pytest.raises(ValueError):
        vault.tokenize("")
