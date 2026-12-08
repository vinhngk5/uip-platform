"""Router quản lý Connection & Ephemeral Diagnostic Task (`/api/v1/connections`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    ConnectionCreateRequest,
    ConnectionResponse,
    DiagnosticTaskResponse,
    PaginatedResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/connections", tags=["Quản lý Kết nối (Connections)"])


@router.get(
    "/",
    response_model=PaginatedResponse[ConnectionResponse],
    summary="Danh sách Connection trong Tenant",
)
async def list_connections(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("connection:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[ConnectionResponse]:
    rows, total = await service.list_connections(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[ConnectionResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=ConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo Connection tái sử dụng trong Workspace",
)
async def create_connection(
    payload: ConnectionCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("connection:write")),
    service: ControlPlaneService = Depends(get_service),
) -> ConnectionResponse:
    row = await service.create_connection(
        principal=principal,
        tenant_id=payload.tenant_id,
        workspace_id=payload.workspace_id,
        name=payload.name,
        connector_definition_id=payload.connector_definition_id,
        endpoint_config=payload.endpoint_config,
        secret_ref_ids=payload.secret_ref_ids,
    )
    return ConnectionResponse.model_validate(row)


@router.get("/{connection_id}", response_model=ConnectionResponse, summary="Chi tiết Connection")
async def get_connection(
    connection_id: str,
    principal: AuthPrincipal = Depends(require_permission("connection:read")),
    service: ControlPlaneService = Depends(get_service),
) -> ConnectionResponse:
    row = await service.get_connection(principal=principal, connection_id=connection_id)
    return ConnectionResponse.model_validate(row)


@router.delete(
    "/{connection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa Connection",
)
async def delete_connection(
    connection_id: str,
    principal: AuthPrincipal = Depends(require_permission("connection:write")),
    service: ControlPlaneService = Depends(get_service),
) -> None:
    await service.delete_connection(principal=principal, connection_id=connection_id)


@router.post(
    "/{connection_id}/verify",
    response_model=DiagnosticTaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Gửi yêu cầu kiểm tra kết nối bất đồng bộ sang Data Plane (Ephemeral Diagnostic Task)",
)
async def verify_connection(
    connection_id: str,
    principal: AuthPrincipal = Depends(require_permission("connection:verify")),
    service: ControlPlaneService = Depends(get_service),
) -> DiagnosticTaskResponse:
    task = await service.request_connection_verification(
        principal=principal,
        connection_id=connection_id,
    )
    return DiagnosticTaskResponse.model_validate(task)
