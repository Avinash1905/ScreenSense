"""Threshold-based metric alert evaluation and dispatch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any


class AlertSeverity(str, Enum):
    """Severity level attached to an alert notification."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertState(str, Enum):
    """Current lifecycle state of a monitored threshold rule."""

    OK = "ok"
    PENDING = "pending"
    FIRING = "firing"


@dataclass(frozen=True)
class ThresholdRule:
    """Metric threshold definition with optional hysteresis and cooldown."""

    rule_id: str
    metric_name: str
    comparison: str  # "gt", "gte", "lt", "lte"
    threshold: float
    severity: AlertSeverity = AlertSeverity.WARNING
    consecutive_breaches: int = 1
    cooldown_seconds: float = 300.0
    resolve_on_recovery: bool = True
    message_template: str = "{metric} is {value:.2f} (threshold {comparison} {threshold:.2f})"

    def __post_init__(self) -> None:
        if self.comparison not in ("gt", "gte", "lt", "lte"):
            raise ValueError(f"Invalid comparison operator: {self.comparison}")
        if self.consecutive_breaches < 1:
            raise ValueError("consecutive_breaches must be >= 1")
        if self.cooldown_seconds < 0:
            raise ValueError("cooldown_seconds must be non-negative")

    def is_breached(self, value: float) -> bool:
        if self.comparison == "gt":
            return value > self.threshold
        if self.comparison == "gte":
            return value >= self.threshold
        if self.comparison == "lt":
            return value < self.threshold
        return value <= self.threshold


@dataclass(frozen=True)
class AlertNotification:
    """Alert payload dispatched to registered notification sinks."""

    rule_id: str
    metric_name: str
    severity: AlertSeverity
    event: str  # "firing" or "resolved"
    value: float
    threshold: float
    message: str
    triggered_at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class _RuleStatus:
    state: AlertState = AlertState.OK
    breach_streak: int = 0
    last_notified_at: datetime | None = None


AlertSink = Callable[[AlertNotification], None]


class ThresholdAlertDispatcher:
    """Evaluates incoming metric readings and dispatches deduplicated alerts."""

    def __init__(self) -> None:
        self._rules: dict[str, ThresholdRule] = {}
        self._statuses: dict[str, _RuleStatus] = {}
        self._sinks: list[AlertSink] = []
        self._history: list[AlertNotification] = []

    def add_rule(self, rule: ThresholdRule) -> None:
        self._rules[rule.rule_id] = rule
        self._statuses.setdefault(rule.rule_id, _RuleStatus())

    def remove_rule(self, rule_id: str) -> bool:
        self._statuses.pop(rule_id, None)
        return self._rules.pop(rule_id, None) is not None

    def add_sink(self, sink: AlertSink) -> None:
        self._sinks.append(sink)

    def get_state(self, rule_id: str) -> AlertState:
        status = self._statuses.get(rule_id)
        return status.state if status is not None else AlertState.OK

    def history(self, limit: int = 100) -> list[AlertNotification]:
        if limit <= 0:
            return []
        return list(self._history[-limit:])

    def _emit(self, notification: AlertNotification) -> None:
        self._history.append(notification)
        for sink in self._sinks:
            sink(notification)

    def evaluate(
        self,
        metric_name: str,
        value: float,
        timestamp: datetime | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> list[AlertNotification]:
        """Evaluate all rules matching ``metric_name`` against ``value``."""
        now = timestamp or datetime.now(tz=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        else:
            now = now.astimezone(timezone.utc)

        emitted: list[AlertNotification] = []
        for rule in self._rules.values():
            if rule.metric_name != metric_name:
                continue
            status = self._statuses.setdefault(rule.rule_id, _RuleStatus())

            if rule.is_breached(value):
                status.breach_streak += 1
                if status.breach_streak < rule.consecutive_breaches:
                    status.state = AlertState.PENDING
                    continue

                in_cooldown = (
                    status.last_notified_at is not None
                    and rule.cooldown_seconds > 0
                    and (now - status.last_notified_at) < timedelta(seconds=rule.cooldown_seconds)
                )
                status.state = AlertState.FIRING
                if in_cooldown:
                    continue

                msg = rule.message_template.format(
                    metric=metric_name,
                    value=value,
                    comparison=rule.comparison,
                    threshold=rule.threshold,
                )
                note = AlertNotification(
                    rule_id=rule.rule_id,
                    metric_name=metric_name,
                    severity=rule.severity,
                    event="firing",
                    value=value,
                    threshold=rule.threshold,
                    message=msg,
                    triggered_at=now,
                    metadata=dict(metadata or {}),
                )
                status.last_notified_at = now
                self._emit(note)
                emitted.append(note)
            else:
                was_firing = status.state == AlertState.FIRING
                status.breach_streak = 0
                status.state = AlertState.OK
                if was_firing and rule.resolve_on_recovery:
                    note = AlertNotification(
                        rule_id=rule.rule_id,
                        metric_name=metric_name,
                        severity=AlertSeverity.INFO,
                        event="resolved",
                        value=value,
                        threshold=rule.threshold,
                        message=f"{metric_name} recovered to {value:.2f}",
                        triggered_at=now,
                        metadata=dict(metadata or {}),
                    )
                    status.last_notified_at = now
                    self._emit(note)
                    emitted.append(note)

        return emitted

    def evaluate_batch(
        self,
        metrics: dict[str, float],
        timestamp: datetime | None = None,
    ) -> list[AlertNotification]:
        """Evaluate a dictionary of metric readings in one pass."""
        notifications: list[AlertNotification] = []
        for metric_name, value in metrics.items():
            notifications.extend(self.evaluate(metric_name, value, timestamp=timestamp))
        return notifications
