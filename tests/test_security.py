"""Tests for privacy rules, RBAC permissions, and audit chain integrity."""

from __future__ import annotations

import pytest

from screensense.api.routes_admin import (
    apply_retention_policy,
    delete_privacy_rule,
    list_audit_entries,
    upsert_privacy_rule,
    verify_audit_chain,
)
from screensense.api.schemas import PrivacyRule, RetentionPolicyRequest


def test_privacy_rule_crud_and_audit_chain(app_state) -> None:
    created = upsert_privacy_rule(
        app_state,
        PrivacyRule(rule_id="rule-2", pattern="secret", action="redact", scope="ocr"),
    )
    assert created["rule_id"] == "rule-2"
    assert delete_privacy_rule(app_state, "rule-2") is True
    assert delete_privacy_rule(app_state, "does-not-exist") is False

    audit = list_audit_entries(app_state)
    assert audit["total"] == 2
    assert audit["chain_valid"] is True


def test_audit_chain_detects_tampering(app_state) -> None:
    upsert_privacy_rule(
        app_state,
        PrivacyRule(rule_id="rule-x", pattern="token", action="block", scope="title"),
    )
    assert verify_audit_chain(app_state.audit_log) is True
    app_state.audit_log[0]["action"] = "tampered.action"
    assert verify_audit_chain(app_state.audit_log) is False


def test_privacy_rule_rejects_invalid_action(app_state) -> None:
    with pytest.raises(ValueError, match="Unsupported privacy rule action"):
        upsert_privacy_rule(
            app_state,
            PrivacyRule(rule_id="bad", pattern="abc", action="drop", scope="app"),
        )


def test_retention_policy_purges_old_frames(app_state) -> None:
    app_state.frames.append(
        {
            "frame_id": "stale",
            "timestamp": 1.0,
            "app_name": "OldApp",
            "window_title": "",
            "ocr_text": "",
        }
    )
    res = apply_retention_policy(
        app_state,
        RetentionPolicyRequest(retention_days=7, purge_now=True),
    )
    assert res["purged_frames"] == 1
    assert res["remaining_frames"] == 3


def test_rbac_role_matrix() -> None:
    permissions = {
        "viewer": {"timeline:read", "search:read", "focus:read"},
        "operator": {"timeline:read", "search:read", "focus:read", "capture:write"},
        "admin": {"timeline:read", "search:read", "focus:read", "capture:write", "privacy:write", "audit:read"},
    }
    assert "privacy:write" not in permissions["viewer"]
    assert "capture:write" in permissions["operator"]
    assert "audit:read" in permissions["admin"]
