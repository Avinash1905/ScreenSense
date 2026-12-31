"""Macro step recorder, template renderer, and JSON serializer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
import re
from typing import Any
import uuid

SCHEMA_VERSION = "1.0"
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class RecorderState(str, Enum):
    """Lifecycle states of a MacroRecorder session."""

    IDLE = "idle"
    RECORDING = "recording"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass(frozen=True)
class MacroStep:
    """Single atomic step inside a recorded macro."""

    step_index: int
    action: str
    target: str = ""
    value: Any = None
    delay_ms: int = 0
    app_name: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.action.strip():
            raise ValueError("MacroStep action must be non-empty")
        if self.delay_ms < 0:
            raise ValueError("delay_ms must be non-negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_index": self.step_index,
            "action": self.action,
            "target": self.target,
            "value": self.value,
            "delay_ms": self.delay_ms,
            "app_name": self.app_name,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MacroStep:
        return cls(
            step_index=int(data["step_index"]),
            action=str(data["action"]),
            target=str(data.get("target", "")),
            value=data.get("value"),
            delay_ms=int(data.get("delay_ms", 0)),
            app_name=str(data.get("app_name", "")),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class MacroRecording:
    """Immutable recorded macro artifact ready for storage or replay."""

    macro_id: str
    name: str
    created_at: str
    steps: tuple[MacroStep, ...]
    parameters: tuple[str, ...] = ()
    schema_version: str = SCHEMA_VERSION
    description: str = ""

    def total_delay_ms(self) -> int:
        return sum(step.delay_ms for step in self.steps)

    def render_steps(self, bindings: Mapping[str, Any]) -> list[MacroStep]:
        """Substitute ``{{param}}`` placeholders across target and string values."""
        missing = [p for p in self.parameters if p not in bindings]
        if missing:
            raise ValueError(f"Missing macro parameter(s): {', '.join(missing)}")

        def _subst(raw: Any) -> Any:
            if not isinstance(raw, str):
                return raw
            return _PLACEHOLDER_RE.sub(lambda m: str(bindings.get(m.group(1), m.group(0))), raw)

        return [
            MacroStep(
                step_index=step.step_index,
                action=step.action,
                target=_subst(step.target),
                value=_subst(step.value),
                delay_ms=step.delay_ms,
                app_name=step.app_name,
                metadata=dict(step.metadata),
            )
            for step in self.steps
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "macro_id": self.macro_id,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
            "parameters": list(self.parameters),
            "steps": [step.to_dict() for step in self.steps],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=False)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MacroRecording:
        raw_steps = data.get("steps", [])
        steps = tuple(MacroStep.from_dict(item) for item in raw_steps)
        return cls(
            macro_id=str(data["macro_id"]),
            name=str(data["name"]),
            created_at=str(data["created_at"]),
            steps=steps,
            parameters=tuple(str(p) for p in data.get("parameters", ())),
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            description=str(data.get("description", "")),
        )

    @classmethod
    def from_json(cls, payload: str) -> MacroRecording:
        return cls.from_dict(json.loads(payload))

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> MacroRecording:
        return cls.from_json(Path(path).read_text(encoding="utf-8"))


class MacroRecorder:
    """Stateful recorder capturing ordered automation steps into a MacroRecording."""

    def __init__(self, name: str, description: str = "", macro_id: str | None = None) -> None:
        if not name.strip():
            raise ValueError("Macro name must be non-empty")
        self.name = name.strip()
        self.description = description
        self.macro_id = macro_id or f"macro_{uuid.uuid4().hex[:12]}"
        self.state: RecorderState = RecorderState.IDLE
        self._steps: list[MacroStep] = []
        self._last_ts: datetime | None = None

    def start(self) -> None:
        if self.state != RecorderState.IDLE:
            raise RuntimeError(f"Cannot start recorder from state '{self.state.value}'")
        self.state = RecorderState.RECORDING
        self._last_ts = datetime.now(tz=timezone.utc)

    def pause(self) -> None:
        if self.state != RecorderState.RECORDING:
            raise RuntimeError("Recorder is not currently recording")
        self.state = RecorderState.PAUSED

    def resume(self) -> None:
        if self.state != RecorderState.PAUSED:
            raise RuntimeError("Recorder is not paused")
        self.state = RecorderState.RECORDING
        self._last_ts = datetime.now(tz=timezone.utc)

    def record_step(
        self,
        action: str,
        target: str = "",
        value: Any = None,
        app_name: str = "",
        delay_ms: int | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> MacroStep:
        """Append a new step while in the RECORDING state."""
        if self.state != RecorderState.RECORDING:
            raise RuntimeError(f"Cannot record step while in state '{self.state.value}'")
        now = datetime.now(tz=timezone.utc)
        if delay_ms is None:
            if self._last_ts is None:
                computed_delay = 0
            else:
                computed_delay = max(0, int((now - self._last_ts).total_seconds() * 1000.0))
        else:
            computed_delay = delay_ms
        self._last_ts = now
        step = MacroStep(
            step_index=len(self._steps),
            action=action,
            target=target,
            value=value,
            delay_ms=computed_delay,
            app_name=app_name,
            metadata=dict(metadata or {}),
        )
        self._steps.append(step)
        return step

    def undo_last(self) -> MacroStep | None:
        """Pop the most recently recorded step if present."""
        return self._steps.pop() if self._steps else None

    def _discover_parameters(self) -> tuple[str, ...]:
        found: list[str] = []
        seen: set[str] = set()
        for step in self._steps:
            for candidate in (step.target, step.value):
                if not isinstance(candidate, str):
                    continue
                for name in _PLACEHOLDER_RE.findall(candidate):
                    if name not in seen:
                        seen.add(name)
                        found.append(name)
        return tuple(found)

    def stop(self) -> MacroRecording:
        """Finalize recording and return an immutable MacroRecording."""
        if self.state not in (RecorderState.RECORDING, RecorderState.PAUSED):
            raise RuntimeError(f"Cannot stop recorder from state '{self.state.value}'")
        self.state = RecorderState.STOPPED
        return MacroRecording(
            macro_id=self.macro_id,
            name=self.name,
            description=self.description,
            created_at=datetime.now(tz=timezone.utc).isoformat(),
            steps=tuple(self._steps),
            parameters=self._discover_parameters(),
        )
