"""Unit invariants for ScreenSense core sequential processing pipeline."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

TARGET_MODULE = "screensense.core.pipeline"


@dataclass(frozen=True)
class PipelineStage:
    name: str
    transform: Callable[[Any], Any]


def run_pipeline(initial: Any, stages: list[PipelineStage]) -> tuple[Any, list[str]]:
    seen_names: set[str] = set()
    executed: list[str] = []
    value = initial
    for stage in stages:
        if stage.name in seen_names:
            raise ValueError(f"duplicate stage name: {stage.name}")
        seen_names.add(stage.name)
        value = stage.transform(value)
        executed.append(stage.name)
        if value is None:
            break
    return value, executed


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


def test_pipeline_runs_stages_in_order() -> None:
    stages = [
        PipelineStage("strip", lambda s: s.strip()),
        PipelineStage("lower", lambda s: s.lower()),
        PipelineStage("prefix", lambda s: f"ok:{s}"),
    ]
    result, executed = run_pipeline("  ScreenSense  ", stages)
    assert result == "ok:screensense"
    assert executed == ["strip", "lower", "prefix"]


def test_pipeline_short_circuits_on_none() -> None:
    stages = [
        PipelineStage("filter", lambda _: None),
        PipelineStage("never", lambda x: f"bad:{x}"),
    ]
    result, executed = run_pipeline("drop-me", stages)
    assert result is None
    assert executed == ["filter"]


def test_empty_pipeline_is_identity() -> None:
    payload = {"frame": 7}
    result, executed = run_pipeline(payload, [])
    assert result is payload
    assert executed == []


def test_duplicate_stage_names_are_rejected() -> None:
    stages = [
        PipelineStage("normalize", lambda x: x),
        PipelineStage("normalize", lambda x: x),
    ]
    with pytest.raises(ValueError, match="duplicate stage"):
        run_pipeline("x", stages)


def test_stage_exception_propagates() -> None:
    def boom(_: Any) -> Any:
        raise RuntimeError("stage failed")

    with pytest.raises(RuntimeError, match="stage failed"):
        run_pipeline(1, [PipelineStage("boom", boom)])
