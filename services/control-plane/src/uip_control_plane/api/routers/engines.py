"""Router quản lý ExecutionEngine (`/api/v1/engines`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import EngineRegisterRequest, EngineResponse, PaginatedResponse
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/engines", tags=["Quản lý Execution Engine"])


@router.get("/", response_model=PaginatedResponse[EngineResponse], summary="Danh sách Engine")
async def list_engines(
    paging: PaginationParams = Depends(),
    _principal: AuthPrincipal = Depends(require_permission("engine:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[EngineResponse]:
    rows, total = await service.list_engines(page=paging.page, page_size=paging.page_size)
    return PaginatedResponse(
        items=[EngineResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=EngineResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký ExecutionEngine mới",
)
async def register_engine(
    payload: EngineRegisterRequest,
    principal: AuthPrincipal = Depends(require_permission("engine:write")),
    service: ControlPlaneService = Depends(get_service),
) -> EngineResponse:
    row = await service.register_engine(principal=principal, payload=payload.model_dump())
    return EngineResponse.model_validate(row)
