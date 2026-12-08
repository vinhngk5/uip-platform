"""Router quản lý Workspace (`/api/v1/workspaces`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    PaginatedResponse,
    WorkspaceCreateRequest,
    WorkspaceResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/workspaces", tags=["Quản lý Workspace"])


@router.get(
    "/",
    response_model=PaginatedResponse[WorkspaceResponse],
    summary="Danh sách Workspace trong Tenant",
)
async def list_workspaces(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("workspace:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[WorkspaceResponse]:
    rows, total = await service.list_workspaces(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[WorkspaceResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo Workspace mới trong Tenant",
)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("workspace:write")),
    service: ControlPlaneService = Depends(get_service),
) -> WorkspaceResponse:
    row = await service.create_workspace(
        principal=principal,
        tenant_id=payload.tenant_id,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
    )
    return WorkspaceResponse.model_validate(row)
