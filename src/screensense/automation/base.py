"""Core protocol, abstract base class, and data types for ScreenSense automation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class AutomationError(Exception):
    """Base exception raised by automation subsystem components."""


class ActionStatus(str, Enum):
    """Outcome state of an automated action execution."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    DRY_RUN = "dry_run"


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(tz=timezone.utc)


@dataclass(frozen=True)
class AutomationEvent:
    """Immutable event emitted by capture, OCR, or memory pipelines."""

    event_id: str
    event_type: str
    timestamp: datetime = field(default_factory=utc_now)
    source: str = "screensense"
    app_name: str = ""
    payload: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.event_id.strip():
            raise AutomationError("event_id must be non-empty")
        if not self.event_type.strip():
            raise AutomationError("event_type must be non-empty")
        if self.timestamp.tzinfo is None:
            object.__setattr__(self, "timestamp", self.timestamp.replace(tzinfo=timezone.utc))
        else:
            object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))

    def to_context(self) -> dict[str, Any]:
        """Flatten core fields and payload into a rule-evaluation context."""
        ctx: dict[str, Any] = dict(self.payload)
        ctx.setdefault("event_id", self.event_id)
        ctx.setdefault("event_type", self.event_type)
        ctx.setdefault("source", self.source)
        ctx.setdefault("app_name", self.app_name)
        ctx.setdefault("timestamp", self.timestamp.isoformat())
        return ctx


@dataclass(frozen=True)
class ActionResult:
    """Result returned by a single automation action handler."""

    action_name: str
    status: ActionStatus
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0


@dataclass(frozen=True)
class AutomationRule:
    """Declarative binding between an event predicate and an action handler."""

    rule_id: str
    name: str
    action_name: str
    enabled: bool = True
    priority: int = 100
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.rule_id.strip():
            raise AutomationError("rule_id must be non-empty")
        if not self.action_name.strip():
            raise AutomationError("action_name must be non-empty")


@dataclass(frozen=True)
class ExecutionRecord:
    """Historical log record emitted whenever a rule handles an event."""

    event_id: str
    rule_id: str
    result: ActionResult
    executed_at: datetime = field(default_factory=utc_now)


ActionHandler = Callable[[AutomationEvent, Mapping[str, Any]], ActionResult]


@runtime_checkable
class AutomationEngine(Protocol):
    """Protocol implemented by ScreenSense automation engines."""

    def register_rule(self, rule: AutomationRule) -> None: ...
    def unregister_rule(self, rule_id: str) -> bool: ...
    def register_action(self, action_name: str, handler: ActionHandler) -> None: ...
    def process_event(self, event: AutomationEvent) -> list[ExecutionRecord]: ...
    def history(self, limit: int = 100) -> list[ExecutionRecord]: ...


class BaseAutomationEngine(ABC):
    """Abstract base class managing action registry and execution history."""

    def __init__(self, max_history: int = 1000, dry_run: bool = False) -> None:
        if max_history <= 0:
            raise ValueError("max_history must be positive")
        self._actions: dict[str, ActionHandler] = {}
        self._rules: dict[str, AutomationRule] = {}
        self._history: list[ExecutionRecord] = []
        self._max_history = max_history
        self.dry_run = dry_run

    def register_rule(self, rule: AutomationRule) -> None:
        """Add or replace an automation rule."""
        self._rules[rule.rule_id] = rule

    def unregister_rule(self, rule_id: str) -> bool:
        """Remove a registered rule by ID."""
        return self._rules.pop(rule_id, None) is not None

    def list_rules(self, enabled_only: bool = False) -> list[AutomationRule]:
        """List registered rules ordered by ascending priority."""
        rules = [r for r in self._rules.values() if not enabled_only or r.enabled]
        rules.sort(key=lambda r: (r.priority, r.rule_id))
        return rules

    def register_action(self, action_name: str, handler: ActionHandler) -> None:
        """Register a callable handler under ``action_name``."""
        if not action_name.strip():
            raise AutomationError("action_name must be non-empty")
        self._actions[action_name] = handler

    def _record(self, event_id: str, rule_id: str, result: ActionResult) -> ExecutionRecord:
        entry = ExecutionRecord(event_id=event_id, rule_id=rule_id, result=result)
        self._history.append(entry)
        if len(self._history) > self._max_history:
            overflow = len(self._history) - self._max_history
            del self._history[:overflow]
        return entry

    def history(self, limit: int = 100) -> list[ExecutionRecord]:
        """Return the most recent execution records."""
        if limit <= 0:
            return []
        return list(self._history[-limit:])

    def _execute_rule(self, rule: AutomationRule, event: AutomationEvent) -> ExecutionRecord:
        if self.dry_run:
            return self._record(
                event.event_id,
                rule.rule_id,
                ActionResult(
                    action_name=rule.action_name,
                    status=ActionStatus.DRY_RUN,
                    message=f"Dry-run skipped execution for rule '{rule.rule_id}'",
                ),
            )
        handler = self._actions.get(rule.action_name)
        if handler is None:
            return self._record(
                event.event_id,
                rule.rule_id,
                ActionResult(
                    action_name=rule.action_name,
                    status=ActionStatus.FAILED,
                    message=f"No handler registered for action '{rule.action_name}'",
                ),
            )
        start = utc_now()
        try:
            result = handler(event, rule.metadata)
        except Exception as exc:
            elapsed = (utc_now() - start).total_seconds() * 1000.0
            result = ActionResult(
                action_name=rule.action_name,
                status=ActionStatus.FAILED,
                message=str(exc),
                duration_ms=elapsed,
            )
        return self._record(event.event_id, rule.rule_id, result)

    @abstractmethod
    def process_event(self, event: AutomationEvent) -> list[ExecutionRecord]:
        """Evaluate rules against ``event`` and execute matching handlers."""


class SimpleAutomationEngine(BaseAutomationEngine):
    """Reference engine matching rules via metadata ``event_type`` equality."""

    def process_event(self, event: AutomationEvent) -> list[ExecutionRecord]:
        records: list[ExecutionRecord] = []
        for rule in self.list_rules(enabled_only=True):
            expected_type = rule.metadata.get("event_type")
            if expected_type and expected_type != event.event_type:
                continue
            expected_app = rule.metadata.get("app_name")
            if expected_app and expected_app.lower() != event.app_name.lower():
                continue
            records.append(self._execute_rule(rule, event))
        return records
