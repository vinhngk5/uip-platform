"""Router truy vấn Nhật ký Kiểm toán (`/api/v1/audit`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import AuditEventResponse, PaginatedResponse
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/audit", tags=["Nhật ký Kiểm toán (Audit)"])


@router.get(
    "/",
    response_model=PaginatedResponse[AuditEventResponse],
    summary="Danh sách AuditEvent trong Tenant",
)
async def list_audit_events(
    tenant_id: str | None = None,
    paging: PaginationParams = Depends(),
    principal: AuthPrincipal = Depends(require_permission("audit:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[AuditEventResponse]:
    rows, total = await service.list_audit_events(
        principal=principal,
        tenant_id=tenant_id,
        page=paging.page,
        page_size=paging.page_size,
    )
    return PaginatedResponse(
        items=[AuditEventResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )
