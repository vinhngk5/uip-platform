"""Router quản lý ExecutionJob, ExecutionAttempt & DiagnosticTask (`/api/v1/jobs`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    DiagnosticTaskResponse,
    ExecutionAttemptResponse,
    ExecutionJobResponse,
    PaginatedResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/jobs", tags=["Quản lý Job & Chẩn đoán"])


@router.get(
    "/",
    response_model=PaginatedResponse[ExecutionJobResponse],
    summary="Danh sách ExecutionJob trong Tenant",
)
async def list_jobs(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("job:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[ExecutionJobResponse]:
    rows, total = await service.list_jobs(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[ExecutionJobResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{job_id}", response_model=ExecutionJobResponse, summary="Chi tiết ExecutionJob")
async def get_job(
    job_id: str,
    principal: AuthPrincipal = Depends(require_permission("job:read")),
    service: ControlPlaneService = Depends(get_service),
) -> ExecutionJobResponse:
    row = await service.get_job(principal=principal, job_id=job_id)
    return ExecutionJobResponse.model_validate(row)


@router.post(
    "/{job_id}/cancel",
    response_model=ExecutionJobResponse,
    summary="Hủy ExecutionJob",
)
async def cancel_job(
    job_id: str,
    principal: AuthPrincipal = Depends(require_permission("job:cancel")),
    service: ControlPlaneService = Depends(get_service),
) -> ExecutionJobResponse:
    row = await service.cancel_job(principal=principal, job_id=job_id)
    return ExecutionJobResponse.model_validate(row)


@router.get(
    "/{job_id}/attempts",
    response_model=PaginatedResponse[ExecutionAttemptResponse],
    summary="Danh sách ExecutionAttempt của một Job",
)
async def list_job_attempts(
    job_id: str,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("job:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[ExecutionAttemptResponse]:
    rows, total = await service.list_job_attempts(
        principal=principal,
        job_id=job_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[ExecutionAttemptResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get(
    "/diagnostics/{task_id}",
    response_model=DiagnosticTaskResponse,
    summary="Tra cứu kết quả Ephemeral Diagnostic Task (verify_connection)",
)
async def get_diagnostic_task(
    task_id: str,
    principal: AuthPrincipal = Depends(require_permission("connection:read")),
    service: ControlPlaneService = Depends(get_service),
) -> DiagnosticTaskResponse:
    row = await service.get_diagnostic_task(principal=principal, task_id=task_id)
    return DiagnosticTaskResponse.model_validate(row)
