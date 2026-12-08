"""Router quản lý danh mục Runtime Image cho phép (`/api/v1/runtimes`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    PaginatedResponse,
    RuntimeRegisterRequest,
    RuntimeResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/runtimes", tags=["Quản lý Runtime"])


@router.get("/", response_model=PaginatedResponse[RuntimeResponse], summary="Danh sách Runtime")
async def list_runtimes(
    paging: PaginationParams = Depends(),
    _principal: AuthPrincipal = Depends(require_permission("runtime:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[RuntimeResponse]:
    rows, total = await service.list_runtimes(page=paging.page, page_size=paging.page_size)
    return PaginatedResponse(
        items=[RuntimeResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=RuntimeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký Runtime Image kèm SHA-256 digest",
)
async def register_runtime(
    payload: RuntimeRegisterRequest,
    principal: AuthPrincipal = Depends(require_permission("runtime:write")),
    service: ControlPlaneService = Depends(get_service),
) -> RuntimeResponse:
    row = await service.register_runtime(principal=principal, payload=payload.model_dump())
    return RuntimeResponse.model_validate(row)
