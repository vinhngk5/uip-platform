"""Router quản lý Pipeline & khởi chạy Job (`/api/v1/pipelines`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from uip_core import PipelineState, ValidationError

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    ExecutionJobResponse,
    PaginatedResponse,
    PipelineCreateRequest,
    PipelineResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/pipelines", tags=["Quản lý Pipeline"])


@router.get(
    "/",
    response_model=PaginatedResponse[PipelineResponse],
    summary="Danh sách Pipeline trong Tenant",
)
async def list_pipelines(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("pipeline:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[PipelineResponse]:
    rows, total = await service.list_pipelines(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[PipelineResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=PipelineResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo Pipeline mới ở trạng thái DRAFT",
)
async def create_pipeline(
    payload: PipelineCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("pipeline:write")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.create_pipeline(
        principal=principal,
        tenant_id=payload.tenant_id,
        workspace_id=payload.workspace_id,
        name=payload.name,
        target_engine=payload.target_engine,
        definition_payload=payload.definition_payload,
        schedule_cron=payload.schedule_cron,
    )
    return PipelineResponse.model_validate(row)


@router.get("/{pipeline_id}", response_model=PipelineResponse, summary="Chi tiết Pipeline")
async def get_pipeline(
    pipeline_id: str,
    principal: AuthPrincipal = Depends(require_permission("pipeline:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.get_pipeline(principal=principal, pipeline_id=pipeline_id)
    return PipelineResponse.model_validate(row)


@router.post(
    "/{pipeline_id}/validate",
    response_model=PipelineResponse,
    summary="Xác thực Pipeline (DRAFT -> VALIDATED)",
)
async def validate_pipeline(
    pipeline_id: str,
    principal: AuthPrincipal = Depends(require_permission("pipeline:write")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.transition_pipeline(
        principal=principal, pipeline_id=pipeline_id, target_state=PipelineState.VALIDATED
    )
    return PipelineResponse.model_validate(row)


@router.post(
    "/{pipeline_id}/deploy",
    response_model=PipelineResponse,
    summary="Triển khai Pipeline (VALIDATED -> DEPLOYED)",
)
async def deploy_pipeline(
    pipeline_id: str,
    principal: AuthPrincipal = Depends(require_permission("pipeline:deploy")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.transition_pipeline(
        principal=principal, pipeline_id=pipeline_id, target_state=PipelineState.DEPLOYED
    )
    return PipelineResponse.model_validate(row)


@router.post(
    "/{pipeline_id}/activate",
    response_model=PipelineResponse,
    summary="Kích hoạt Pipeline (DEPLOYED/PAUSED -> ACTIVE)",
)
async def activate_pipeline(
    pipeline_id: str,
    principal: AuthPrincipal = Depends(require_permission("pipeline:deploy")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.transition_pipeline(
        principal=principal, pipeline_id=pipeline_id, target_state=PipelineState.ACTIVE
    )
    return PipelineResponse.model_validate(row)


@router.post(
    "/{pipeline_id}/pause",
    response_model=PipelineResponse,
    summary="Tạm dừng Pipeline (ACTIVE -> PAUSED)",
)
async def pause_pipeline(
    pipeline_id: str,
    principal: AuthPrincipal = Depends(require_permission("pipeline:deploy")),
    service: ControlPlaneService = Depends(get_service),
) -> PipelineResponse:
    row = await service.transition_pipeline(
        principal=principal, pipeline_id=pipeline_id, target_state=PipelineState.PAUSED
    )
    return PipelineResponse.model_validate(row)


@router.post(
    "/{pipeline_id}/jobs",
    response_model=ExecutionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Khởi chạy ExecutionJob mới kèm Idempotency-Key",
)
async def submit_pipeline_job(
    pipeline_id: str,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    x_trace_id: Annotated[str | None, Header(alias="X-Trace-Id")] = None,
    principal: AuthPrincipal = Depends(require_permission("job:run")),
    service: ControlPlaneService = Depends(get_service),
) -> ExecutionJobResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise ValidationError(
            message="Cần truyền header 'Idempotency-Key' khi khởi chạy ExecutionJob.",
            error_code="IDEMPOTENCY_KEY_REQUIRED",
        )
    job, created = await service.submit_job(
        principal=principal,
        pipeline_id=pipeline_id,
        idempotency_key=idempotency_key.strip(),
        trace_id=x_trace_id,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return ExecutionJobResponse.model_validate(job)
