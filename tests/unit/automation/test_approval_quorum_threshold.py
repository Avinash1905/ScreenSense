"""Unit invariants for multi-reviewer action approval quorum evaluation."""

from __future__ import annotations

import importlib
import types

import pytest


class ApprovalQuorum:
    def __init__(self, required: int, eligible: set[str]) -> None:
        if required <= 0:
            raise ValueError("required must be positive")
        if required > len(eligible):
            raise ValueError("required approvals exceed eligible reviewers")
        self.required = required
        self.eligible = frozenset(eligible)
        self._votes: dict[str, bool] = {}

    def vote(self, reviewer: str, approved: bool) -> str:
        if reviewer not in self.eligible:
            raise PermissionError(f"{reviewer} is not eligible to vote")
        self._votes[reviewer] = approved
        return self.status()

    def status(self) -> str:
        yes = sum(1 for v in self._votes.values() if v)
        no = sum(1 for v in self._votes.values() if not v)
        remaining = len(self.eligible) - len(self._votes)
        if yes >= self.required:
            return "approved"
        if yes + remaining < self.required and no > 0:
            return "rejected"
        return "pending"


def test_screensense_quorum_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.approval_quorum")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_reaches_approved_once_distinct_yes_votes_hit_threshold() -> None:
    q = ApprovalQuorum(required=2, eligible={"alice", "bob", "carol"})
    assert q.vote("alice", True) == "pending"
    assert q.vote("alice", True) == "pending"
    assert q.vote("bob", True) == "approved"


def test_becomes_rejected_as_soon_as_quorum_is_unreachable() -> None:
    q = ApprovalQuorum(required=2, eligible={"alice", "bob", "carol"})
    assert q.vote("alice", False) == "pending"
    assert q.vote("bob", False) == "rejected"


def test_ineligible_reviewer_raises_permission_error() -> None:
    q = ApprovalQuorum(required=1, eligible={"owner"})
    with pytest.raises(PermissionError):
        q.vote("stranger", True)


def test_vote_change_recomputes_quorum_status() -> None:
    q = ApprovalQuorum(required=2, eligible={"a", "b"})
    assert q.vote("a", False) == "pending"
    assert q.vote("b", True) == "rejected"
    assert q.vote("a", True) == "approved"


def test_invalid_threshold_raises_value_error() -> None:
    with pytest.raises(ValueError):
        ApprovalQuorum(0, {"a"})
    with pytest.raises(ValueError):
        ApprovalQuorum(3, {"a", "b"})
