"""Router quản lý Plugin & vòng đời 8 trạng thái (`/api/v1/plugins`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from uip_core import PluginState

from uip_control_plane.api.deps import PaginationParams, get_service, require_permission
from uip_control_plane.api.schemas import (
    PaginatedResponse,
    PluginRegisterRequest,
    PluginVersionResponse,
)
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal

router = APIRouter(prefix="/plugins", tags=["Quản lý Plugin"])


@router.get(
    "/",
    response_model=PaginatedResponse[PluginVersionResponse],
    summary="Danh sách Plugin",
)
async def list_plugins(
    paging: PaginationParams = Depends(),
    _principal: AuthPrincipal = Depends(require_permission("plugin:read")),
    service: ControlPlaneService = Depends(get_service),
) -> PaginatedResponse[PluginVersionResponse]:
    rows, total = await service.list_plugins(page=paging.page, page_size=paging.page_size)
    return PaginatedResponse(
        items=[PluginVersionResponse.model_validate(r) for r in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "/",
    response_model=PluginVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký manifest Plugin mới ở trạng thái DISCOVERED",
)
async def register_plugin(
    payload: PluginRegisterRequest,
    principal: AuthPrincipal = Depends(require_permission("plugin:write")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.register_plugin(
        principal=principal,
        manifest_data=payload.manifest,
        artifact_uri=payload.artifact_uri,
        artifact_sha256=payload.artifact_sha256,
    )
    return PluginVersionResponse.model_validate(row)


@router.post(
    "/{plugin_id}/versions/{version}/validate",
    response_model=PluginVersionResponse,
    summary="Xác thực manifest và chuyển sang VALIDATED",
)
async def validate_plugin(
    plugin_id: str,
    version: str,
    principal: AuthPrincipal = Depends(require_permission("plugin:write")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.transition_plugin(
        principal=principal,
        plugin_id=plugin_id,
        version=version,
        target_state=PluginState.VALIDATED,
    )
    return PluginVersionResponse.model_validate(row)


@router.post(
    "/{plugin_id}/versions/{version}/approve",
    response_model=PluginVersionResponse,
    summary="Phê duyệt Plugin (chỉ Platform Admin)",
)
async def approve_plugin(
    plugin_id: str,
    version: str,
    principal: AuthPrincipal = Depends(require_permission("plugin:approve")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.transition_plugin(
        principal=principal,
        plugin_id=plugin_id,
        version=version,
        target_state=PluginState.APPROVED,
    )
    return PluginVersionResponse.model_validate(row)


@router.post(
    "/{plugin_id}/versions/{version}/install",
    response_model=PluginVersionResponse,
    summary="Cài đặt Plugin và đăng ký ConnectorDefinition (INSTALLED)",
)
async def install_plugin(
    plugin_id: str,
    version: str,
    principal: AuthPrincipal = Depends(require_permission("plugin:approve")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.transition_plugin(
        principal=principal,
        plugin_id=plugin_id,
        version=version,
        target_state=PluginState.INSTALLED,
    )
    return PluginVersionResponse.model_validate(row)


@router.post(
    "/{plugin_id}/versions/{version}/enable",
    response_model=PluginVersionResponse,
    summary="Kích hoạt Plugin sẵn sàng chạy trong Data Plane (ENABLED)",
)
async def enable_plugin(
    plugin_id: str,
    version: str,
    principal: AuthPrincipal = Depends(require_permission("plugin:approve")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.transition_plugin(
        principal=principal,
        plugin_id=plugin_id,
        version=version,
        target_state=PluginState.ENABLED,
    )
    return PluginVersionResponse.model_validate(row)


@router.post(
    "/{plugin_id}/versions/{version}/disable",
    response_model=PluginVersionResponse,
    summary="Tạm vô hiệu hóa Plugin (DISABLED)",
)
async def disable_plugin(
    plugin_id: str,
    version: str,
    principal: AuthPrincipal = Depends(require_permission("plugin:approve")),
    service: ControlPlaneService = Depends(get_service),
) -> PluginVersionResponse:
    row = await service.transition_plugin(
        principal=principal,
        plugin_id=plugin_id,
        version=version,
        target_state=PluginState.DISABLED,
    )
    return PluginVersionResponse.model_validate(row)
