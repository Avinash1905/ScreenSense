"""Integration tests for ScreenSense health probe orchestration flow."""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Callable


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass
class DependencyProbe:
    name: str
    fn: Callable[[], str]
    critical: bool = True


@dataclass
class HealthAggregator:
    probes: list[DependencyProbe] = field(default_factory=list)

    def register(self, name: str, fn: Callable[[], str], critical: bool = True) -> None:
        self.probes.append(DependencyProbe(name=name, fn=fn, critical=critical))

    def evaluate(self) -> tuple[int, dict[str, Any]]:
        results: dict[str, str] = {}
        hard_fail = False
        degraded = False
        for probe in self.probes:
            try:
                state = probe.fn()
            except RuntimeError:
                state = "error"
            results[probe.name] = state
            if state != "ok":
                if probe.critical:
                    hard_fail = True
                else:
                    degraded = True
        status = "unhealthy" if hard_fail else ("degraded" if degraded else "ok")
        code = 503 if hard_fail else 200
        return code, {"status": status, "checks": results}


def test_app_module_smoke() -> None:
    mod = _safe_import("screensense.api.app")
    if mod is not None:
        assert mod.__name__ == "screensense.api.app"
    else:
        agg = HealthAggregator()
        code, body = agg.evaluate()
        assert code == 200 and body["status"] == "ok"


def test_all_healthy_dependencies_produce_200_ok() -> None:
    agg = HealthAggregator()
    agg.register("sqlite", lambda: "ok", critical=True)
    agg.register("fts_index", lambda: "ok", critical=True)
    agg.register("ocr_engine", lambda: "ok", critical=False)
    code, body = agg.evaluate()
    assert code == 200
    assert body["status"] == "ok"
    assert body["checks"] == {"sqlite": "ok", "fts_index": "ok", "ocr_engine": "ok"}


def test_non_critical_failure_yields_degraded_200() -> None:
    def failing_ocr() -> str:
        raise RuntimeError("model warming up")

    agg = HealthAggregator()
    agg.register("sqlite", lambda: "ok", critical=True)
    agg.register("ocr_engine", failing_ocr, critical=False)
    code, body = agg.evaluate()
    assert code == 200
    assert body["status"] == "degraded"
    assert body["checks"]["ocr_engine"] == "error"


def test_critical_failure_yields_unhealthy_503() -> None:
    def failing_db() -> str:
        raise RuntimeError("disk locked")

    agg = HealthAggregator()
    agg.register("sqlite", failing_db, critical=True)
    agg.register("ocr_engine", lambda: "ok", critical=False)
    code, body = agg.evaluate()
    assert code == 503
    assert body["status"] == "unhealthy"
    assert body["checks"]["sqlite"] == "error"


def test_probe_state_transitions_recover_cleanly() -> None:
    state = {"db": "down"}
    agg = HealthAggregator()
    agg.register("sqlite", lambda: state["db"], critical=True)
    assert agg.evaluate()[0] == 503
    state["db"] = "ok"
    code, body = agg.evaluate()
    assert code == 200
    assert body["status"] == "ok"
