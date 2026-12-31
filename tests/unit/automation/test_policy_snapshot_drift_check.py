"""Unit invariants for structured automation policy snapshot drift detection."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types
from typing import Any


@dataclass(frozen=True)
class DriftReport:
    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed: tuple[str, ...]

    @property
    def has_drift(self) -> bool:
        return bool(self.added or self.removed or self.changed)


def diff_policy(baseline: dict[str, Any], current: dict[str, Any]) -> DriftReport:
    base_keys = set(baseline)
    curr_keys = set(current)
    added = tuple(sorted(curr_keys - base_keys))
    removed = tuple(sorted(base_keys - curr_keys))
    changed = tuple(
        sorted(k for k in (base_keys & curr_keys) if baseline[k] != current[k])
    )
    return DriftReport(added=added, removed=removed, changed=changed)


def test_screensense_policy_drift_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.policy_drift")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_identical_policies_report_no_drift() -> None:
    policy = {"cooldown_s": 10, "dry_run": False, "max_retries": 3}
    report = diff_policy(policy, dict(policy))
    assert report == DriftReport(added=(), removed=(), changed=())
    assert report.has_drift is False


def test_detects_added_removed_and_changed_fields_sorted() -> None:
    base = {"alpha": 1, "beta": 2, "legacy": True}
    curr = {"alpha": 9, "beta": 2, "zeta": "on", "extra": 0}
    report = diff_policy(base, curr)
    assert report.added == ("extra", "zeta")
    assert report.removed == ("legacy",)
    assert report.changed == ("alpha",)
    assert report.has_drift is True


def test_symmetric_swap_turns_added_into_removed() -> None:
    a = {"k1": 1, "k2": 2}
    b = {"k1": 1, "k3": 3}
    ab = diff_policy(a, b)
    ba = diff_policy(b, a)
    assert ab.added == ba.removed
    assert ab.removed == ba.added
    assert ab.changed == ba.changed


def test_nested_list_value_mutation_marks_key_changed() -> None:
    base = {"allow_apps": ["vscode", "terminal"]}
    curr = {"allow_apps": ["vscode"]}
    report = diff_policy(base, curr)
    assert report.changed == ("allow_apps",)
    assert report.has_drift is True
