"""Declarative trigger-condition rule evaluator with cooldown throttling."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
import re
from typing import Any

from .base import AutomationEvent


class Operator(str, Enum):
    """Supported scalar and collection comparison operators."""

    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    CONTAINS = "contains"
    STARTSWITH = "startswith"
    ENDSWITH = "endswith"
    REGEX = "regex"
    IN = "in"
    EXISTS = "exists"


def resolve_field(data: Mapping[str, Any], path: str) -> tuple[bool, Any]:
    """Resolve a dotted path (e.g. ``window.title``) inside a mapping."""
    current: Any = data
    for part in path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


@dataclass(frozen=True)
class FieldCondition:
    """Leaf predicate evaluated against a dotted field in an event context."""

    field_path: str
    operator: Operator
    expected: Any = None
    case_sensitive: bool = False

    def evaluate(self, context: Mapping[str, Any]) -> bool:
        exists, actual = resolve_field(context, self.field_path)
        op = self.operator

        if op == Operator.EXISTS:
            want_exists = True if self.expected is None else bool(self.expected)
            return exists == want_exists
        if not exists:
            return False

        def _norm_str(val: Any) -> str:
            text = str(val)
            return text if self.case_sensitive else text.lower()

        if op == Operator.EQ:
            if isinstance(actual, str) and isinstance(self.expected, str):
                return _norm_str(actual) == _norm_str(self.expected)
            return actual == self.expected
        if op == Operator.NE:
            if isinstance(actual, str) and isinstance(self.expected, str):
                return _norm_str(actual) != _norm_str(self.expected)
            return actual != self.expected
        if op in (Operator.GT, Operator.GTE, Operator.LT, Operator.LTE):
            try:
                if op == Operator.GT:
                    return actual > self.expected
                if op == Operator.GTE:
                    return actual >= self.expected
                if op == Operator.LT:
                    return actual < self.expected
                return actual <= self.expected
            except TypeError:
                return False
        if op == Operator.CONTAINS:
            if isinstance(actual, (list, tuple, set, frozenset)):
                return self.expected in actual
            return _norm_str(self.expected) in _norm_str(actual)
        if op == Operator.STARTSWITH:
            return _norm_str(actual).startswith(_norm_str(self.expected))
        if op == Operator.ENDSWITH:
            return _norm_str(actual).endswith(_norm_str(self.expected))
        if op == Operator.REGEX:
            flags = 0 if self.case_sensitive else re.IGNORECASE
            return re.search(str(self.expected), str(actual), flags) is not None
        if op == Operator.IN:
            if not isinstance(self.expected, Iterable):
                return False
            if isinstance(actual, str):
                target = _norm_str(actual)
                return any(_norm_str(item) == target for item in self.expected)
            return actual in self.expected
        return False


@dataclass(frozen=True)
class ConditionGroup:
    """Boolean combinator over FieldCondition or nested ConditionGroup nodes."""

    mode: str  # "all", "any", "not"
    children: tuple[FieldCondition | ConditionGroup, ...]

    def __post_init__(self) -> None:
        if self.mode not in ("all", "any", "not"):
            raise ValueError("mode must be 'all', 'any', or 'not'")
        if self.mode == "not" and len(self.children) != 1:
            raise ValueError("'not' group requires exactly one child")

    def evaluate(self, context: Mapping[str, Any]) -> bool:
        if not self.children:
            return True
        if self.mode == "all":
            return all(child.evaluate(context) for child in self.children)
        if self.mode == "any":
            return any(child.evaluate(context) for child in self.children)
        return not self.children[0].evaluate(context)


ConditionNode = FieldCondition | ConditionGroup


@dataclass(frozen=True)
class TriggerRule:
    """Trigger rule combining event-type filter, condition tree, and cooldown."""

    rule_id: str
    event_types: frozenset[str]
    condition: ConditionNode
    action_name: str
    priority: int = 100
    cooldown_seconds: float = 0.0
    enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.rule_id.strip():
            raise ValueError("rule_id must be non-empty")
        if self.cooldown_seconds < 0:
            raise ValueError("cooldown_seconds must be non-negative")


@dataclass(frozen=True)
class TriggerMatch:
    """Evaluation output describing a matched rule."""

    rule: TriggerRule
    event_id: str
    matched_at: datetime


class TriggerEvaluator:
    """Evaluates AutomationEvents against registered TriggerRules with cooldowns."""

    def __init__(self, rules: Iterable[TriggerRule] = ()) -> None:
        self._rules: dict[str, TriggerRule] = {}
        self._last_fired: dict[str, datetime] = {}
        for rule in rules:
            self.add_rule(rule)

    def add_rule(self, rule: TriggerRule) -> None:
        self._rules[rule.rule_id] = rule

    def remove_rule(self, rule_id: str) -> bool:
        self._last_fired.pop(rule_id, None)
        return self._rules.pop(rule_id, None) is not None

    def reset_cooldowns(self) -> None:
        self._last_fired.clear()

    def _in_cooldown(self, rule: TriggerRule, now: datetime) -> bool:
        if rule.cooldown_seconds <= 0:
            return False
        previous = self._last_fired.get(rule.rule_id)
        if previous is None:
            return False
        return (now - previous) < timedelta(seconds=rule.cooldown_seconds)

    def evaluate(
        self,
        event: AutomationEvent,
        now: datetime | None = None,
    ) -> list[TriggerMatch]:
        """Return matching TriggerRules ordered by priority and record cooldown."""
        anchor = now or event.timestamp
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        else:
            anchor = anchor.astimezone(timezone.utc)

        context = event.to_context()
        candidates = sorted(
            self._rules.values(),
            key=lambda r: (r.priority, r.rule_id),
        )
        matches: list[TriggerMatch] = []

        for rule in candidates:
            if not rule.enabled:
                continue
            if rule.event_types and event.event_type not in rule.event_types:
                continue
            if self._in_cooldown(rule, anchor):
                continue
            if rule.condition.evaluate(context):
                self._last_fired[rule.rule_id] = anchor
                matches.append(
                    TriggerMatch(rule=rule, event_id=event.event_id, matched_at=anchor)
                )
        return matches
