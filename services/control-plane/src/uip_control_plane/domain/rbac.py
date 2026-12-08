"""Ma trận phân quyền RBAC chuẩn hóa của nền tảng UIP."""

from __future__ import annotations

from collections.abc import Iterable

from uip_core import SystemRole

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "auth:manage",
        "tenant:read",
        "tenant:write",
        "workspace:read",
        "workspace:write",
        "plugin:read",
        "plugin:write",
        "plugin:approve",
        "connector:read",
        "connector:create",
        "connection:read",
        "connection:write",
        "connection:verify",
        "pipeline:read",
        "pipeline:write",
        "pipeline:deploy",
        "engine:read",
        "engine:write",
        "runtime:read",
        "runtime:write",
        "job:read",
        "job:run",
        "job:cancel",
        "worker:read",
        "worker:write",
        "secret:read",
        "secret:write",
        "audit:read",
    }
)

ROLE_PERMISSIONS: dict[SystemRole, frozenset[str]] = {
    SystemRole.PLATFORM_ADMIN: ALL_PERMISSIONS,
    SystemRole.TENANT_ADMIN: frozenset(
        {
            "auth:manage",
            "tenant:read",
            "workspace:read",
            "workspace:write",
            "plugin:read",
            "connector:read",
            "connector:create",
            "connection:read",
            "connection:write",
            "connection:verify",
            "pipeline:read",
            "pipeline:write",
            "pipeline:deploy",
            "engine:read",
            "runtime:read",
            "job:read",
            "job:run",
            "job:cancel",
            "worker:read",
            "secret:read",
            "secret:write",
            "audit:read",
        }
    ),
    SystemRole.DEVELOPER: frozenset(
        {
            "workspace:read",
            "plugin:read",
            "connector:read",
            "connector:create",
            "connection:read",
            "connection:write",
            "connection:verify",
            "pipeline:read",
            "pipeline:write",
            "pipeline:deploy",
            "engine:read",
            "runtime:read",
            "job:read",
            "job:run",
            "secret:read",
        }
    ),
    SystemRole.OPERATOR: frozenset(
        {
            "workspace:read",
            "plugin:read",
            "connector:read",
            "connection:read",
            "connection:verify",
            "pipeline:read",
            "engine:read",
            "runtime:read",
            "job:read",
            "job:run",
            "job:cancel",
            "worker:read",
            "audit:read",
        }
    ),
    SystemRole.VIEWER: frozenset(
        {
            "workspace:read",
            "plugin:read",
            "connector:read",
            "connection:read",
            "pipeline:read",
            "engine:read",
            "runtime:read",
            "job:read",
        }
    ),
}


def resolve_permissions(
    roles: Iterable[str],
    custom_role_permissions: dict[str, set[str]] | None = None,
) -> set[str]:
    """Tổng hợp tập quyền hiệu lực từ danh sách vai trò hệ thống và vai trò tùy chỉnh."""
    resolved: set[str] = set()
    custom_map = custom_role_permissions or {}
    for role_name in roles:
        try:
            sys_role = SystemRole(role_name)
            resolved.update(ROLE_PERMISSIONS[sys_role])
        except ValueError:
            if role_name in custom_map:
                resolved.update(custom_map[role_name])
    return resolved
