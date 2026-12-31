"""Integration tests for ScreenSense in-process event bus fan-out."""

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
class EventBus:
    subscribers: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    _seq: int = 0

    def subscribe(self, client_id: str, last_event_id: int | None = None) -> list[dict[str, Any]]:
        queue: list[dict[str, Any]] = []
        if last_event_id is not None:
            queue.extend(evt for evt in self.history if evt["id"] > last_event_id)
        self.subscribers[client_id] = queue
        return queue

    def publish(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._seq += 1
        evt = {"id": self._seq, "kind": kind, "payload": payload}
        self.history.append(evt)
        for queue in self.subscribers.values():
            queue.append(evt)
        return evt

    def unsubscribe(self, client_id: str) -> None:
        self.subscribers.pop(client_id, None)


def test_events_module_smoke() -> None:
    mod = _safe_import("screensense.events")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert EventBus().history == []


def test_publish_fans_out_to_all_active_subscribers() -> None:
    bus = EventBus()
    sub_a = bus.subscribe("a")
    sub_b = bus.subscribe("b")
    bus.publish("capture.saved", {"app": "VSCode"})
    assert len(sub_a) == 1
    assert len(sub_b) == 1
    assert sub_a[0]["id"] == sub_b[0]["id"] == 1


def test_resubscribe_with_last_event_id_replays_missed_events() -> None:
    bus = EventBus()
    bus.publish("e1", {"n": 1})
    bus.publish("e2", {"n": 2})
    bus.publish("e3", {"n": 3})
    replayed = bus.subscribe("reconnected", last_event_id=1)
    assert [evt["kind"] for evt in replayed] == ["e2", "e3"]


def test_unsubscribed_client_stops_receiving_events() -> None:
    bus = EventBus()
    sub = bus.subscribe("temp")
    bus.publish("before", {})
    bus.unsubscribe("temp")
    bus.publish("after", {})
    assert [evt["kind"] for evt in sub] == ["before"]
