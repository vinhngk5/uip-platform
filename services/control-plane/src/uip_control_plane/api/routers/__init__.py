"""Tổng hợp 14 router REST API `/api/v1/*` của Control Plane."""

from __future__ import annotations

from fastapi import APIRouter

from uip_control_plane.api.routers import (
    audit,
    auth,
    connections,
    connectors,
    engines,
    health,
    jobs,
    pipelines,
    plugins,
    runtimes,
    secrets,
    tenants,
    workers,
    workspaces,
)


def build_v1_router() -> APIRouter:
    """Gắn toàn bộ 14 nhóm router dưới tiền tố `/api/v1`."""
    api_router = APIRouter(prefix="/api/v1")
    for sub_router in (
        auth.router,
        tenants.router,
        workspaces.router,
        plugins.router,
        connectors.router,
        connections.router,
        pipelines.router,
        engines.router,
        runtimes.router,
        jobs.router,
        workers.router,
        secrets.router,
        audit.router,
        health.router,
    ):
        api_router.include_router(sub_router)
    return api_router
