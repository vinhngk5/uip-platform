"""Khởi tạo ứng dụng FastAPI Control Plane Modular Monolith và chuẩn hóa lỗi song ngữ."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from uip_core import (
    InvalidStateTransitionError,
    TenantAccessDeniedError,
    UIPCoreError,
    ValidationError,
)

from uip_control_plane.api.routers import build_v1_router
from uip_control_plane.application.errors import (
    ConflictError,
    ForbiddenActionError,
    ResourceNotFoundError,
)
from uip_control_plane.config import ControlPlaneSettings
from uip_control_plane.infrastructure.auth import (
    AuthenticationError,
    JwtAuthVerifier,
    LocalJwksDevIssuer,
)
from uip_control_plane.infrastructure.database import create_engine_and_sessionmaker
from uip_control_plane.infrastructure.orm_models import Base


def _status_code_for_error(exc: UIPCoreError) -> int:
    """Ánh xạ phân cấp ngoại lệ `UIPCoreError` sang mã trạng thái HTTP chuẩn."""
    if isinstance(exc, AuthenticationError):
        return status.HTTP_401_UNAUTHORIZED
    if isinstance(exc, (ForbiddenActionError, TenantAccessDeniedError)):
        return status.HTTP_403_FORBIDDEN
    if isinstance(exc, ResourceNotFoundError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, (ConflictError, InvalidStateTransitionError)):
        return status.HTTP_409_CONFLICT
    if isinstance(exc, ValidationError):
        return status.HTTP_422_UNPROCESSABLE_CONTENT
    return status.HTTP_400_BAD_REQUEST


def create_app(
    settings: ControlPlaneSettings | None = None,
    *,
    auto_create_schema: bool = False,
) -> FastAPI:
    """Khởi tạo thực thể `FastAPI` cho Control Plane kèm Local JWKS, DB Async và Error Handlers."""
    cfg = settings or ControlPlaneSettings.from_env()
    engine, session_factory = create_engine_and_sessionmaker(cfg.database_url)
    local_issuer = (
        LocalJwksDevIssuer(issuer=cfg.oidc_issuer, audience=cfg.oidc_audience)
        if cfg.enable_local_jwks_issuer
        else None
    )
    verifier = JwtAuthVerifier(
        issuer=cfg.oidc_issuer,
        audience=cfg.oidc_audience,
        jwks_provider=local_issuer,
        static_jwks_json=cfg.oidc_jwks_json,
    )

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        if auto_create_schema:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        yield
        await engine.dispose()

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        description="Mặt phẳng điều khiển Modular Monolith của nền tảng tích hợp UIP.",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.local_jwks_issuer = local_issuer
    app.state.jwt_verifier = verifier

    @app.exception_handler(UIPCoreError)
    async def handle_uip_error(_request: Request, exc: UIPCoreError) -> JSONResponse:
        return JSONResponse(
            status_code=_status_code_for_error(exc),
            content=exc.to_dict(),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_fastapi_validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error_code": "INVALID_REQUEST_PAYLOAD",
                "message": "Dữ liệu yêu cầu gửi lên API không hợp lệ.",
                "details": {"errors": exc.errors()},
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error_code": "INTERNAL_SERVER_ERROR",
                "message": "Hệ thống gặp sự cố nội bộ. Vui lòng thử lại sau.",
                "details": {},
            },
        )

    app.include_router(build_v1_router())
    return app
