"""Router quản lý ConnectorDefinition & ConnectorInstance (`/api/v1/connectors`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    ConnectorDefinitionResponse,
    ConnectorInstanceCreateRequest,
    ConnectorInstanceResponse,
    PaginatedResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/connectors", tags=["Quản lý Đầu nối (Connectors)"])


@router.get(
    "/definitions",
    response_model=PaginatedResponse[ConnectorDefinitionResponse],
    summary="Danh sách đặc tả ConnectorDefinition từ Plugin đã cài đặt",
)
async def list_connector_definitions(
    paging: PaginationParams = Depends(),
    _principal: AuthPrincipal = Depends(require_permission("connector:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[ConnectorDefinitionResponse]:
    rows, total = await service.list_connector_definitions(
        page=paging.page, page_size=paging.page_size
    )
    return PaginatedResponse(
        items=[ConnectorDefinitionResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get(
    "/instances",
    response_model=PaginatedResponse[ConnectorInstanceResponse],
    summary="Danh sách ConnectorInstance trong Tenant",
)
async def list_connector_instances(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("connector:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[ConnectorInstanceResponse]:
    rows, total = await service.list_connector_instances(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[ConnectorInstanceResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/instances",
    response_model=ConnectorInstanceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo ConnectorInstance cho Pipeline",
)
async def create_connector_instance(
    payload: ConnectorInstanceCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("connector:create")),
    service: ControlPlaneService = Depends(get_service),
) -> ConnectorInstanceResponse:
    row = await service.create_connector_instance(
        principal=principal,
        tenant_id=payload.tenant_id,
        workspace_id=payload.workspace_id,
        connector_definition_id=payload.connector_definition_id,
        connection_id=payload.connection_id,
        name=payload.name,
        direction=payload.direction,
        config=payload.config,
    )
    return ConnectorInstanceResponse.model_validate(row)
