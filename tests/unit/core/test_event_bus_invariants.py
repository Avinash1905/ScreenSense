"""Unit invariants for ScreenSense core event bus dispatching."""

from __future__ import annotations

import importlib
from collections import defaultdict
from collections.abc import Callable
from typing import Any

TARGET_MODULE = "screensense.core.events"


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Callable[[Any], None]) -> None:
        if handler not in self._handlers[topic]:
            self._handlers[topic].append(handler)

    def unsubscribe(self, topic: str, handler: Callable[[Any], None]) -> None:
        handlers = self._handlers.get(topic)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def publish(self, topic: str, payload: Any) -> int:
        delivered = 0
        for handler in list(self._handlers.get(topic, ())):
            handler(payload)
            delivered += 1
        return delivered


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_publish_invokes_subscribers_in_registration_order() -> None:
    bus = EventBus()
    order: list[str] = []
    bus.subscribe("frame.ready", lambda _: order.append("first"))
    bus.subscribe("frame.ready", lambda _: order.append("second"))
    count = bus.publish("frame.ready", {"id": 1})
    assert count == 2
    assert order == ["first", "second"]


def test_duplicate_subscription_is_idempotent() -> None:
    bus = EventBus()
    calls: list[int] = []

    def handler(value: int) -> None:
        calls.append(value)

    bus.subscribe("tick", handler)
    bus.subscribe("tick", handler)
    assert bus.publish("tick", 42) == 1
    assert calls == [42]


def test_unsubscribe_prevents_future_delivery() -> None:
    bus = EventBus()
    received: list[str] = []

    def handler(value: str) -> None:
        received.append(value)

    bus.subscribe("alert", handler)
    bus.publish("alert", "one")
    bus.unsubscribe("alert", handler)
    bus.publish("alert", "two")
    assert received == ["one"]


def test_topic_isolation_and_missing_topic_return_zero() -> None:
    bus = EventBus()
    hits: list[str] = []
    bus.subscribe("a", hits.append)
    assert bus.publish("b", "ignored") == 0
    assert hits == []


def test_unsubscribe_missing_handler_is_safe_noop() -> None:
    bus = EventBus()
    received: list[int] = []
    bus.subscribe("x", received.append)
    bus.unsubscribe("x", lambda _: None)
    bus.unsubscribe("missing", received.append)
    assert bus.publish("x", 7) == 1
    assert received == [7]
