"""Automation engine interfaces and shared data models for ScreenSense."""

from .base import (
    ActionResult,
    ActionStatus,
    AutomationEngine,
    AutomationError,
    AutomationEvent,
    AutomationRule,
    BaseAutomationEngine,
    ExecutionRecord,
    SimpleAutomationEngine,
)

__all__ = [
    "ActionResult",
    "ActionStatus",
    "AutomationEngine",
    "AutomationError",
    "AutomationEvent",
    "AutomationRule",
    "BaseAutomationEngine",
    "ExecutionRecord",
    "SimpleAutomationEngine",
]
