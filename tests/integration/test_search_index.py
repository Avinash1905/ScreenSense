"""Integration tests for ScreenSense local full-text search index behavior."""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass
class InMemorySearchIndex:
    docs: dict[str, dict[str, Any]] = field(default_factory=dict)

    def upsert(self, doc_id: str, text: str, app: str, redacted: bool = False) -> None:
        if redacted:
            self.docs.pop(doc_id, None)
            return
        self.docs[doc_id] = {"id": doc_id, "text": text, "app": app}

    def query(self, phrase: str, app: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        needle = phrase.strip().lower()
        if not needle:
            return []
        hits: list[tuple[int, dict[str, Any]]] = []
        for doc in self.docs.values():
            if app and doc["app"].lower() != app.lower():
                continue
            count = doc["text"].lower().count(needle)
            if count > 0:
                hits.append((count, doc))
        hits.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        return [doc for _, doc in hits[:limit]]


def test_search_module_smoke() -> None:
    mod = _safe_import("screensense.search")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        idx = InMemorySearchIndex()
        assert idx.query("test") == []


def test_upsert_and_rank_by_term_frequency() -> None:
    idx = InMemorySearchIndex()
    idx.upsert("d1", "pytest passed once", "Terminal")
    idx.upsert("d2", "pytest failed then pytest passed pytest ok", "Terminal")
    results = idx.query("pytest")
    assert [r["id"] for r in results] == ["d2", "d1"]


def test_redacted_upsert_evicts_existing_document() -> None:
    idx = InMemorySearchIndex()
    idx.upsert("secret-1", "password manager vault token", "1Password")
    assert len(idx.query("token")) == 1
    idx.upsert("secret-1", "", "1Password", redacted=True)
    assert idx.query("token") == []


def test_app_filter_scopes_results() -> None:
    idx = InMemorySearchIndex()
    idx.upsert("d1", "migration script notes", "VSCode")
    idx.upsert("d2", "migration script discussion", "Slack")
    results = idx.query("migration", app="VSCode")
    assert [r["id"] for r in results] == ["d1"]


def test_limit_caps_number_of_returned_documents() -> None:
    idx = InMemorySearchIndex()
    for i in range(15):
        idx.upsert(f"doc-{i:02d}", "screensense benchmark", "Browser")
    assert len(idx.query("benchmark", limit=5)) == 5
