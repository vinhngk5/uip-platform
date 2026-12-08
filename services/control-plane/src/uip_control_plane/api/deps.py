"""Các FastAPI dependencies dùng chung cho xác thực JWT/API Key, RBAC và phân trang."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Header, Query, Request

from uip_control_plane.application.errors import ForbiddenActionError
from uip_control_plane.application.services import ControlPlaneService
from uip_control_plane.domain.models import AuthPrincipal
from uip_control_plane.infrastructure.auth import (
    AuthenticationError,
    JwtAuthVerifier,
    LocalJwksDevIssuer,
)


async def get_service(request: Request) -> AsyncIterator[ControlPlaneService]:
    """Cung cấp `ControlPlaneService` gắn với một phiên DB Async cho mỗi request."""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield ControlPlaneService(session)


def get_local_issuer(request: Request) -> LocalJwksDevIssuer | None:
    """Lấy `LocalJwksDevIssuer` từ `app.state` (nếu được bật)."""
    issuer: LocalJwksDevIssuer | None = request.app.state.local_jwks_issuer
    return issuer


async def get_current_principal(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    service: ControlPlaneService = Depends(get_service),
) -> AuthPrincipal:
    """Xác thực chủ thể qua Bearer JWT (JWKS) hoặc `X-API-Key` (tuyệt đối không bypass ở dev)."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        verifier: JwtAuthVerifier = request.app.state.jwt_verifier
        custom_roles = await service.get_custom_role_permissions(None)
        return verifier.verify(token, custom_role_permissions=custom_roles)

    if x_api_key:
        principal = await service.authenticate_api_key(x_api_key.strip())
        if principal is None:
            raise AuthenticationError(
                message="API Key không hợp lệ hoặc đã bị thu hồi.",
                error_code="INVALID_API_KEY",
            )
        return principal

    raise AuthenticationError(
        message="Thiếu thông tin xác thực. Vui lòng cung cấp Bearer JWT hoặc X-API-Key.",
        error_code="AUTHENTICATION_REQUIRED",
    )


def require_permission(
    permission: str,
) -> Callable[..., Coroutine[Any, Any, AuthPrincipal]]:
    """Dependency kiểm tra quyền RBAC chi tiết trước khi vào handler."""

    async def _checker(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> AuthPrincipal:
        if not principal.has_permission(permission):
            raise ForbiddenActionError(
                message=f"Tài khoản không có quyền '{permission}' để thực hiện thao tác này.",
                details={"required_permission": permission},
            )
        return principal

    return _checker


class PaginationParams:
    """Tham số phân trang chuẩn cho các endpoint liệt kê."""

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="Số trang (bắt đầu từ 1)."),
        page_size: int = Query(default=20, ge=1, le=100, description="Số phần tử mỗi trang."),
    ) -> None:
        self.page = page
        self.page_size = page_size
