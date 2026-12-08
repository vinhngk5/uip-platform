"""Router quản lý Tenant (`/api/v1/tenants`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import PaginatedResponse, TenantCreateRequest, TenantResponse
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/tenants", tags=["Quản lý Tenant"])


@router.get("/", response_model=PaginatedResponse[TenantResponse], summary="Danh sách Tenant")
async def list_tenants(
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("tenant:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[TenantResponse]:
    rows, total = await service.list_tenants(
        principal=principal, page=paging.page, page_size=paging.page_size
    )
    return PaginatedResponse(
        items=[TenantResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=TenantResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo Tenant mới (chỉ Platform Admin)",
)
async def create_tenant(
    payload: TenantCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("tenant:write")),
    service: ControlPlaneService = Depends(get_service),
) -> TenantResponse:
    row = await service.create_tenant(
        principal=principal,
        slug=payload.slug,
        name=payload.name,
        max_concurrent_jobs=payload.max_concurrent_jobs,
    )
    return TenantResponse.model_validate(row)


@router.get("/{tenant_id}", response_model=TenantResponse, summary="Chi tiết Tenant")
async def get_tenant(
    tenant_id: str,
    principal: AuthPrincipal = Depends(require_permission("tenant:read")),
    service: ControlPlaneService = Depends(get_service),
) -> TenantResponse:
    row = await service.get_tenant(principal=principal, tenant_id=tenant_id)
    return TenantResponse.model_validate(row)
