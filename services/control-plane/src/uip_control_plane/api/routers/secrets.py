"""Router quản lý SecretReference (chỉ metadata, không lộ bí mật thô) (`/api/v1/secrets`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    PaginatedResponse,
    SecretReferenceCreateRequest,
    SecretReferenceResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/secrets", tags=["Quản lý Tham chiếu Bí mật"])


@router.get(
    "/",
    response_model=PaginatedResponse[SecretReferenceResponse],
    summary="Danh sách SecretReference trong Tenant",
)
async def list_secrets(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("secret:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[SecretReferenceResponse]:
    rows, total = await service.list_secret_references(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[SecretReferenceResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=SecretReferenceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký SecretReference mới (tuyệt đối không lưu giá trị bí mật thô)",
)
async def create_secret_reference(
    payload: SecretReferenceCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("secret:write")),
    service: ControlPlaneService = Depends(get_service),
) -> SecretReferenceResponse:
    row = await service.create_secret_reference(
        principal=principal,
        tenant_id=payload.tenant_id,
        provider=payload.provider,
        secret_key=payload.secret_key,
        version=payload.version,
    )
    return SecretReferenceResponse.model_validate(row)
