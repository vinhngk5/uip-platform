"""Gói 12 module nghiệp vụ của Control Plane Modular Monolith."""

from __future__ import annotations

MODULE_NAMES: tuple[str, ...] = (
    "identity",
    "tenants",
    "workspaces",
    "plugins",
    "connectors",
    "connections",
    "pipelines",
    "engines",
    "runtimes",
    "jobs",
    "secrets",
    "audit",
)

__all__ = ["MODULE_NAMES"]
