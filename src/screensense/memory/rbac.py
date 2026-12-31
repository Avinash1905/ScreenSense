"""Role-based access control (RBAC) policy enforcement for timeline memory."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum

from .base import MemoryEntry, MemoryError, ensure_utc


class Permission(str, Enum):
    """Fine-grained operations guarded by RBAC."""

    READ = "memory:read"
    WRITE = "memory:write"
    DELETE = "memory:delete"
    EXPORT = "memory:export"
    AUDIT_READ = "audit:read"
    POLICY_MANAGE = "policy:manage"


class AuthorizationError(MemoryError):
    """Raised when a principal attempts an unauthorized memory action."""


@dataclass(frozen=True)
class RoleDefinition:
    """Named role bundling a set of permissions and optional constraints."""

    name: str
    permissions: frozenset[Permission]
    description: str = ""


DEFAULT_ROLES: dict[str, RoleDefinition] = {
    "viewer": RoleDefinition(
        name="viewer",
        permissions=frozenset({Permission.READ}),
        description="Read-only timeline search access.",
    ),
    "analyst": RoleDefinition(
        name="analyst",
        permissions=frozenset({Permission.READ, Permission.WRITE, Permission.EXPORT}),
        description="Read, write, and export timeline memory.",
    ),
    "auditor": RoleDefinition(
        name="auditor",
        permissions=frozenset({Permission.READ, Permission.AUDIT_READ}),
        description="Read timeline entries and inspect audit logs.",
    ),
    "admin": RoleDefinition(
        name="admin",
        permissions=frozenset(Permission),
        description="Full administrative access across memory and policy.",
    ),
}


@dataclass(frozen=True)
class Principal:
    """Authenticated caller subject to RBAC evaluation."""

    principal_id: str
    roles: frozenset[str]
    allowed_apps: frozenset[str] | None = None
    denied_apps: frozenset[str] = frozenset()
    denied_tags: frozenset[str] = frozenset()
    max_lookback_hours: float | None = None
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.principal_id.strip():
            raise ValueError("principal_id must be non-empty")
        object.__setattr__(self, "roles", frozenset(r.lower() for r in self.roles))
        if self.allowed_apps is not None:
            object.__setattr__(
                self, "allowed_apps", frozenset(a.lower() for a in self.allowed_apps)
            )
        object.__setattr__(self, "denied_apps", frozenset(a.lower() for a in self.denied_apps))
        object.__setattr__(self, "denied_tags", frozenset(t.lower() for t in self.denied_tags))


@dataclass(frozen=True)
class AccessDecision:
    """Auditable outcome returned by RBACPolicy.evaluate()."""

    allowed: bool
    principal_id: str
    permission: Permission
    reason: str
    target_id: str | None = None


class RBACPolicy:
    """Evaluates permissions and entry-level scope restrictions for principals."""

    def __init__(
        self,
        roles: dict[str, RoleDefinition] | None = None,
        default_deny: bool = True,
    ) -> None:
        source = roles if roles is not None else DEFAULT_ROLES
        self._roles: dict[str, RoleDefinition] = {k.lower(): v for k, v in source.items()}
        self.default_deny = default_deny

    def register_role(self, role: RoleDefinition) -> None:
        """Add or replace a role definition."""
        self._roles[role.name.lower()] = role

    def effective_permissions(self, principal: Principal) -> frozenset[Permission]:
        """Union all permissions granted by the principal's assigned roles."""
        granted: set[Permission] = set()
        for role_name in principal.roles:
            role = self._roles.get(role_name)
            if role is not None:
                granted.update(role.permissions)
        return frozenset(granted)

    def evaluate(
        self,
        principal: Principal,
        permission: Permission,
        entry: MemoryEntry | None = None,
        now: datetime | None = None,
    ) -> AccessDecision:
        """Determine whether ``principal`` may perform ``permission`` on ``entry``."""
        perms = self.effective_permissions(principal)
        target_id = entry.entry_id if entry is not None else None

        if permission not in perms:
            if self.default_deny or not principal.roles:
                return AccessDecision(
                    allowed=False,
                    principal_id=principal.principal_id,
                    permission=permission,
                    reason=f"Missing required permission: {permission.value}",
                    target_id=target_id,
                )

        if entry is not None:
            app = entry.app_name.strip().lower()
            if app and app in principal.denied_apps:
                return AccessDecision(
                    allowed=False,
                    principal_id=principal.principal_id,
                    permission=permission,
                    reason=f"Application '{entry.app_name}' is denied for principal",
                    target_id=target_id,
                )
            if principal.allowed_apps is not None and app not in principal.allowed_apps:
                return AccessDecision(
                    allowed=False,
                    principal_id=principal.principal_id,
                    permission=permission,
                    reason=f"Application '{entry.app_name}' is outside allowed scope",
                    target_id=target_id,
                )
            if principal.denied_tags:
                entry_tags = {t.lower() for t in entry.tags}
                blocked = entry_tags & principal.denied_tags
                if blocked:
                    return AccessDecision(
                        allowed=False,
                        principal_id=principal.principal_id,
                        permission=permission,
                        reason=f"Entry carries denied tag(s): {', '.join(sorted(blocked))}",
                        target_id=target_id,
                    )
            if principal.max_lookback_hours is not None:
                anchor = ensure_utc(now or datetime.now(tz=timezone.utc))
                earliest = anchor - timedelta(hours=principal.max_lookback_hours)
                if entry.captured_at < earliest:
                    return AccessDecision(
                        allowed=False,
                        principal_id=principal.principal_id,
                        permission=permission,
                        reason="Entry predates principal max_lookback_hours window",
                        target_id=target_id,
                    )

        return AccessDecision(
            allowed=True,
            principal_id=principal.principal_id,
            permission=permission,
            reason="Granted by role policy",
            target_id=target_id,
        )

    def require(
        self,
        principal: Principal,
        permission: Permission,
        entry: MemoryEntry | None = None,
        now: datetime | None = None,
    ) -> AccessDecision:
        """Enforce authorization, raising AuthorizationError if denied."""
        decision = self.evaluate(principal, permission, entry=entry, now=now)
        if not decision.allowed:
            raise AuthorizationError(decision.reason)
        return decision

    def filter_readable(
        self,
        principal: Principal,
        entries: Iterable[MemoryEntry],
        now: datetime | None = None,
    ) -> list[MemoryEntry]:
        """Return only entries the principal is allowed to read."""
        return [
            entry
            for entry in entries
            if self.evaluate(principal, Permission.READ, entry=entry, now=now).allowed
        ]
