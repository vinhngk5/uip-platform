"""Router xác thực OIDC / Local JWKS Dev Issuer, API Keys & hồ sơ người dùng (`/api/v1/auth`)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, status

from uip_control_plane.api.deps import (
    get_current_principal,
    get_local_issuer,
    get_service,
    require_permission,
)
from uip_control_plane.api.schemas import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
    LocalTokenRequest,
    TokenResponse,
    UserCreateRequest,
    UserResponse,
)
from uip_control_plane.application.errors import ForbiddenActionError
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal
from uip_control_plane.infrastructure.auth import LocalJwksDevIssuer

router = APIRouter(prefix="/auth", tags=["Xác thực & Định danh"])


@router.get("/.well-known/jwks.json", summary="Công bố khóa công khai JWKS cục bộ")
async def get_jwks(
    issuer: LocalJwksDevIssuer | None = Depends(get_local_issuer),
) -> dict[str, Any]:
    if issuer is None:
        return {"keys": []}
    return issuer.jwks()


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Cấp phát JWT RS256 (Local Dev Issuer)",
)
async def issue_local_dev_token(
    request: Request,
    payload: LocalTokenRequest,
    issuer: LocalJwksDevIssuer | None = Depends(get_local_issuer),
) -> TokenResponse:
    if issuer is None:
        raise ForbiddenActionError(
            message="Local JWKS Dev Issuer đã bị tắt trong cấu hình hiện tại."
        )
    ttl = int(request.app.state.settings.token_ttl_seconds)
    token = issuer.issue_token(
        subject=payload.subject,
        tenant_id=payload.tenant_id,
        roles=payload.roles,
        ttl_seconds=ttl,
        is_service_account=payload.is_service_account,
    )
    return TokenResponse(access_token=token, expires_in=ttl)


@router.get("/me", summary="Xem thông tin danh tính và quyền hiệu lực hiện tại")
async def get_me(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, Any]:
    return {
        "subject": principal.subject,
        "tenant_id": principal.tenant_id,
        "roles": list(principal.roles),
        "permissions": sorted(principal.permissions),
        "auth_method": principal.auth_method,
        "is_service_account": principal.is_service_account,
    }


@router.post(
    "/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo API Key mới (trả khóa thô một lần duy nhất)",
)
async def create_api_key(
    payload: ApiKeyCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("auth:manage")),
    service: ControlPlaneService = Depends(get_service),
) -> ApiKeyCreatedResponse:
    row, raw_key = await service.create_api_key(
        principal=principal,
        tenant_id=payload.tenant_id,
        name=payload.name,
        roles=payload.roles,
    )
    data = ApiKeyResponse.model_validate(row).model_dump()
    data["raw_key"] = raw_key
    return ApiKeyCreatedResponse.model_validate(data)


@router.post(
    "/api-keys/{key_id}/rotate",
    response_model=ApiKeyCreatedResponse,
    summary="Xoay vòng API Key (thu hồi khóa cũ và cấp khóa mới)",
)
async def rotate_api_key(
    key_id: str,
    principal: AuthPrincipal = Depends(require_permission("auth:manage")),
    service: ControlPlaneService = Depends(get_service),
) -> ApiKeyCreatedResponse:
    row, raw_key = await service.rotate_api_key(principal=principal, key_id=key_id)
    data = ApiKeyResponse.model_validate(row).model_dump()
    data["raw_key"] = raw_key
    return ApiKeyCreatedResponse.model_validate(data)


@router.delete(
    "/api-keys/{key_id}",
    response_model=ApiKeyResponse,
    summary="Thu hồi vĩnh viễn API Key",
)
async def revoke_api_key(
    key_id: str,
    principal: AuthPrincipal = Depends(require_permission("auth:manage")),
    service: ControlPlaneService = Depends(get_service),
) -> ApiKeyResponse:
    row = await service.revoke_api_key(principal=principal, key_id=key_id)
    return ApiKeyResponse.model_validate(row)


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo người dùng hoặc tài khoản dịch vụ trong Tenant",
)
async def create_user(
    payload: UserCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("auth:manage")),
    service: ControlPlaneService = Depends(get_service),
) -> UserResponse:
    row = await service.create_user(
        principal=principal,
        tenant_id=payload.tenant_id,
        email=payload.email,
        display_name=payload.display_name,
        roles=payload.roles,
        is_service_account=payload.is_service_account,
    )
    return UserResponse.model_validate(row)
