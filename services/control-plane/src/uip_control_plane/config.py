"""Cấu hình tập trung cho Control Plane (`services/control-plane`)."""

from __future__ import annotations

import os

from pydantic import BaseModel, ConfigDict, Field


class ControlPlaneSettings(BaseModel):
    """Cấu hình vận hành của Control Plane nạp từ biến môi trường."""

    model_config = ConfigDict(extra="forbid")

    app_name: str = "Universal Integration Platform (UIP) - Control Plane"
    api_prefix: str = "/api/v1"
    database_url: str = Field(
        default="sqlite+aiosqlite:///./uip_control_plane.db",
        description="Chuỗi kết nối SQLAlchemy async (PostgreSQL asyncpg hoặc SQLite test).",
    )
    oidc_issuer: str = "https://uip-local-auth.internal"
    oidc_audience: str = "uip-control-plane"
    oidc_jwks_json: str | None = None
    enable_local_jwks_issuer: bool = True
    token_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    default_page_size: int = Field(default=20, ge=1, le=200)
    max_page_size: int = Field(default=100, ge=1, le=500)

    @classmethod
    def from_env(cls) -> ControlPlaneSettings:
        """Khởi tạo cấu hình từ các biến môi trường `UIP_*`."""
        return cls(
            database_url=os.environ.get(
                "UIP_DATABASE_URL",
                "sqlite+aiosqlite:///./uip_control_plane.db",
            ),
            oidc_issuer=os.environ.get("UIP_OIDC_ISSUER", "https://uip-local-auth.internal"),
            oidc_audience=os.environ.get("UIP_OIDC_AUDIENCE", "uip-control-plane"),
            oidc_jwks_json=os.environ.get("UIP_OIDC_JWKS_JSON"),
            enable_local_jwks_issuer=(
                os.environ.get("UIP_ENABLE_LOCAL_JWKS", "true").lower() == "true"
            ),
        )
