"""Router quản lý Data Plane Workers (`/api/v1/workers`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    PaginatedResponse,
    WorkerHeartbeatRequest,
    WorkerResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/workers", tags=["Quản lý Worker"])


@router.get("/", response_model=PaginatedResponse[WorkerResponse], summary="Danh sách Worker")
async def list_workers(
    paging: PaginationParams = Depends(),
    _principal: AuthPrincipal = Depends(require_permission("worker:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[WorkerResponse]:
    rows, total = await service.list_workers(page=paging.page, page_size=paging.page_size)
    return PaginatedResponse(
        items=[WorkerResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post("/heartbeat", response_model=WorkerResponse, summary="Cập nhật heartbeat Worker")
async def worker_heartbeat(
    payload: WorkerHeartbeatRequest,
    _principal: AuthPrincipal = Depends(require_permission("worker:write")),
    service: ControlPlaneService = Depends(get_service),
) -> WorkerResponse:
    row = await service.record_worker_heartbeat(
        worker_id=payload.worker_id,
        hostname=payload.hostname,
        queues=payload.queues,
        active_jobs=payload.active_jobs,
    )
    return WorkerResponse.model_validate(row)
