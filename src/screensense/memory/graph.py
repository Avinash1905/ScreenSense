"""Entity and URL history graph linker for ScreenSense frames."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass, field
import re
from urllib.parse import urlparse

from .base import MemoryEntry

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")
_TICKET_RE = re.compile(r"\b[A-Z]{2,6}-\d{1,6}\b")
_TAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_\-]{1,31})")
_HANDLE_RE = re.compile(r"(?<!\w)@([A-Za-z][A-Za-z0-9_\-]{1,31})")


@dataclass(frozen=True)
class EntityNode:
    """Canonical entity extracted from one or more captured frames."""

    node_id: str
    kind: str  # "url", "domain", "app", "ticket", "tag", "handle"
    label: str


@dataclass(frozen=True)
class LinkedFrame:
    """Frame linked to an entity node with edge weight."""

    frame_id: str
    shared_entities: int
    entity_ids: tuple[str, ...] = ()


@dataclass
class _EntityMeta:
    node: EntityNode
    frames: set[str] = field(default_factory=set)
    occurrences: int = 0


def extract_entities(entry: MemoryEntry) -> list[EntityNode]:
    """Extract normalized entities (app, URLs, domains, tickets, tags, handles)."""
    found: dict[str, EntityNode] = {}

    def _add(kind: str, label: str) -> None:
        norm = label.strip().lower()
        if not norm:
            return
        node_id = f"{kind}:{norm}"
        if node_id not in found:
            found[node_id] = EntityNode(node_id=node_id, kind=kind, label=norm)

    if entry.app_name:
        _add("app", entry.app_name)

    for tag in entry.tags:
        _add("tag", tag)

    urls: list[str] = []
    if entry.url:
        urls.append(entry.url)
    urls.extend(_URL_RE.findall(entry.text))

    for raw_url in urls:
        clean_url = raw_url.rstrip(".,;:!?")
        _add("url", clean_url)
        parsed = urlparse(clean_url if "://" in clean_url else f"https://{clean_url}")
        if parsed.hostname:
            _add("domain", parsed.hostname)

    for ticket in _TICKET_RE.findall(entry.text):
        _add("ticket", ticket)

    for tag in _TAG_RE.findall(entry.text):
        _add("tag", tag)

    for handle in _HANDLE_RE.findall(entry.text):
        _add("handle", handle)

    return list(found.values())


class EntityHistoryGraph:
    """Maintains cross-frame entity and URL associations for history linking."""

    def __init__(self) -> None:
        self._entities: dict[str, _EntityMeta] = {}
        self._frame_to_entities: dict[str, set[str]] = defaultdict(set)
        self._cooccurrence: dict[str, Counter[str]] = defaultdict(Counter)

    @property
    def frame_count(self) -> int:
        return len(self._frame_to_entities)

    @property
    def entity_count(self) -> int:
        return len(self._entities)

    def link_entry(self, entry: MemoryEntry) -> list[EntityNode]:
        """Extract entities from ``entry`` and update the bipartite graph."""
        nodes = extract_entities(entry)
        frame_id = entry.frame_id
        existing = self._frame_to_entities[frame_id]
        new_ids: list[str] = []

        for node in nodes:
            meta = self._entities.get(node.node_id)
            if meta is None:
                meta = _EntityMeta(node=node)
                self._entities[node.node_id] = meta
            meta.occurrences += 1
            if frame_id not in meta.frames:
                meta.frames.add(frame_id)
                new_ids.append(node.node_id)

        all_ids = existing | set(new_ids)
        for src in new_ids:
            for dst in all_ids:
                if src != dst:
                    self._cooccurrence[src][dst] += 1
                    self._cooccurrence[dst][src] += 1

        existing.update(new_ids)
        return nodes

    def link_many(self, entries: Iterable[MemoryEntry]) -> int:
        """Link multiple entries and return the number processed."""
        count = 0
        for entry in entries:
            self.link_entry(entry)
            count += 1
        return count

    def frames_for_entity(self, node_id: str) -> list[str]:
        """Return sorted frame IDs associated with an entity node."""
        meta = self._entities.get(node_id.lower())
        return sorted(meta.frames) if meta else []

    def related_frames(self, frame_id: str, limit: int = 10) -> list[LinkedFrame]:
        """Find frames sharing the most entities with ``frame_id``."""
        source_entities = self._frame_to_entities.get(frame_id)
        if not source_entities:
            return []

        shared: dict[str, set[str]] = defaultdict(set)
        for entity_id in source_entities:
            for other_frame in self._entities[entity_id].frames:
                if other_frame != frame_id:
                    shared[other_frame].add(entity_id)

        ranked = [
            LinkedFrame(
                frame_id=other_frame,
                shared_entities=len(entity_set),
                entity_ids=tuple(sorted(entity_set)),
            )
            for other_frame, entity_set in shared.items()
        ]
        ranked.sort(key=lambda item: (item.shared_entities, item.frame_id), reverse=True)
        return ranked[:limit]

    def related_entities(
        self, node_id: str, limit: int = 10
    ) -> list[tuple[EntityNode, int]]:
        """Return entities that most frequently co-occur with ``node_id``."""
        key = node_id.lower()
        counter = self._cooccurrence.get(key)
        if not counter:
            return []
        return [
            (self._entities[other_id].node, weight)
            for other_id, weight in counter.most_common(limit)
            if other_id in self._entities
        ]

    def shortest_path(self, start_frame: str, end_frame: str) -> list[str] | None:
        """Find a shortest alternating frame/entity path between two frames."""
        if start_frame not in self._frame_to_entities or end_frame not in self._frame_to_entities:
            return None
        if start_frame == end_frame:
            return [start_frame]

        visited: set[tuple[str, str]] = {("frame", start_frame)}
        queue: deque[tuple[str, str, list[str]]] = deque(
            [("frame", start_frame, [start_frame])]
        )
        while queue:
            kind, current, path = queue.popleft()
            if kind == "frame":
                for entity_id in sorted(self._frame_to_entities[current]):
                    state = ("entity", entity_id)
                    if state not in visited:
                        visited.add(state)
                        queue.append(("entity", entity_id, path + [entity_id]))
            else:
                for next_frame in sorted(self._entities[current].frames):
                    if next_frame == end_frame:
                        return path + [next_frame]
                    state = ("frame", next_frame)
                    if state not in visited:
                        visited.add(state)
                        queue.append(("frame", next_frame, path + [next_frame]))
        return None

    def top_entities(self, kind: str | None = None, limit: int = 15) -> list[tuple[EntityNode, int]]:
        """Return most frequent entities globally or filtered by kind."""
        items = [
            (meta.node, len(meta.frames))
            for meta in self._entities.values()
            if kind is None or meta.node.kind == kind.lower()
        ]
        items.sort(key=lambda pair: (pair[1], pair[0].node_id), reverse=True)
        return items[:limit]
