"""Privacy rules, data retention, and audit chain administration routes."""

from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any, Dict, List, Optional

from screensense.api.app import ScreenSenseState
from screensense.api.schemas import (
    AuditEntry,
    PrivacyRule,
    RetentionPolicyRequest,
    RetentionPolicyResponse,
    serialize_model,
)

try:  # pragma: no cover - optional dependency
    from fastapi import APIRouter, HTTPException, Query

    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover
    APIRouter = None  # type: ignore[assignment,misc]
    HTTPException = Exception  # type: ignore[assignment,misc]
    Query = None  # type: ignore[assignment,misc]
    FASTAPI_AVAILABLE = False

VALID_RULE_ACTIONS = frozenset({"redact", "block", "allow"})
VALID_RULE_SCOPES = frozenset({"app", "title", "ocr"})


def _append_audit(state: ScreenSenseState, actor: str, action: str, resource: str) -> Dict[str, Any]:
    prev_hash = state.audit_log[-1]["entry_hash"] if state.audit_log else "0" * 64
    ts = time.time()
    payload = f"{prev_hash}|{ts:.6f}|{actor}|{action}|{resource}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    entry = {
        "entry_id": uuid.uuid4().hex[:12],
        "timestamp": ts,
        "actor": actor,
        "action": action,
        "resource": resource,
        "prev_hash": prev_hash,
        "entry_hash": digest,
    }
    state.audit_log.append(entry)
    return entry


def list_privacy_rules(state: ScreenSenseState) -> List[Dict[str, Any]]:
    return [dict(rule) for rule in state.privacy_rules]


def upsert_privacy_rule(
    state: ScreenSenseState,
    rule: PrivacyRule,
    actor: str = "admin",
) -> Dict[str, Any]:
    action = rule.action.lower()
    scope = rule.scope.lower()
    if action not in VALID_RULE_ACTIONS:
        raise ValueError(f"Unsupported privacy rule action: {rule.action!r}")
    if scope not in VALID_RULE_SCOPES:
        raise ValueError(f"Unsupported privacy rule scope: {rule.scope!r}")
    if not rule.pattern.strip():
        raise ValueError("Privacy rule pattern must not be empty.")

    rule_dict = serialize_model(rule)
    if not rule_dict.get("rule_id"):
        rule_dict["rule_id"] = uuid.uuid4().hex[:10]
    rule_dict["action"] = action
    rule_dict["scope"] = scope

    for idx, existing in enumerate(state.privacy_rules):
        if existing.get("rule_id") == rule_dict["rule_id"]:
            state.privacy_rules[idx] = rule_dict
            _append_audit(state, actor, "privacy.rule.update", rule_dict["rule_id"])
            return rule_dict

    state.privacy_rules.append(rule_dict)
    _append_audit(state, actor, "privacy.rule.create", rule_dict["rule_id"])
    return rule_dict


def delete_privacy_rule(state: ScreenSenseState, rule_id: str, actor: str = "admin") -> bool:
    for idx, existing in enumerate(state.privacy_rules):
        if existing.get("rule_id") == rule_id:
            state.privacy_rules.pop(idx)
            _append_audit(state, actor, "privacy.rule.delete", rule_id)
            return True
    return False


def apply_retention_policy(
    state: ScreenSenseState,
    request: RetentionPolicyRequest,
    *,
    now: Optional[float] = None,
    actor: str = "admin",
) -> Dict[str, Any]:
    if request.retention_days < 0:
        raise ValueError("retention_days must be non-negative.")

    state.retention_days = request.retention_days
    state.config.retention_days = request.retention_days
    purged = 0

    if request.purge_now:
        ref = time.time() if now is None else now
        cutoff = ref - (request.retention_days * 86400.0)
        kept: List[Dict[str, Any]] = []
        for frame in state.frames:
            if float(frame.get("timestamp", ref)) < cutoff:
                purged += 1
            else:
                kept.append(frame)
        state.frames = kept

    _append_audit(
        state,
        actor,
        "retention.update",
        f"days={request.retention_days},purged={purged}",
    )
    return serialize_model(
        RetentionPolicyResponse(
            retention_days=state.retention_days,
            purged_frames=purged,
            remaining_frames=len(state.frames),
        )
    )


def verify_audit_chain(entries: List[Dict[str, Any]]) -> bool:
    """Validate the SHA-256 hash chain across audit entries."""
    expected_prev = "0" * 64
    for entry in entries:
        if entry.get("prev_hash") != expected_prev:
            return False
        payload = (
            f"{entry['prev_hash']}|{float(entry['timestamp']):.6f}|"
            f"{entry['actor']}|{entry['action']}|{entry['resource']}"
        )
        computed = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        if entry.get("entry_hash") != computed:
            return False
        expected_prev = computed
    return True


def list_audit_entries(state: ScreenSenseState, limit: int = 100) -> Dict[str, Any]:
    safe_limit = max(1, min(limit, 1000))
    items = [serialize_model(AuditEntry(**e)) for e in state.audit_log[-safe_limit:]]
    return {
        "entries": items,
        "total": len(state.audit_log),
        "chain_valid": verify_audit_chain(state.audit_log),
    }


def build_router(state: ScreenSenseState) -> Any:
    if not FASTAPI_AVAILABLE:
        return None

    router = APIRouter(tags=["admin", "privacy", "audit"])

    @router.get("/privacy/rules")
    def get_rules() -> Dict[str, Any]:
        rules = list_privacy_rules(state)
        return {"rules": rules, "total": len(rules), "privacy_paused": state.privacy_paused}

    @router.post("/privacy/rules")
    def post_rule(rule: PrivacyRule) -> Dict[str, Any]:
        try:
            return upsert_privacy_rule(state, rule)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.delete("/privacy/rules/{rule_id}")
    def remove_rule(rule_id: str) -> Dict[str, Any]:
        if not delete_privacy_rule(state, rule_id):
            raise HTTPException(status_code=404, detail=f"Privacy rule {rule_id!r} not found")
        return {"deleted": True, "rule_id": rule_id}

    @router.post("/retention")
    def post_retention(payload: RetentionPolicyRequest) -> Dict[str, Any]:
        try:
            return apply_retention_policy(state, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/audit")
    def get_audit(limit: int = Query(100, ge=1, le=1000)) -> Dict[str, Any]:
        return list_audit_entries(state, limit=limit)

    return router
