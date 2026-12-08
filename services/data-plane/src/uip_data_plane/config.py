"""Cấu hình vận hành của Data Plane (`services/data-plane`)."""

from __future__ import annotations

import os

from pydantic import BaseModel, ConfigDict, Field


class DataPlaneSettings(BaseModel):
    """Cấu hình cho Outbox Relay, Celery Worker, Diagnostics và RuntimeManager."""

    model_config = ConfigDict(extra="forbid")

    database_url: str = Field(
        default="sqlite+aiosqlite:///./uip_control_plane.db",
        description="Chuỗi kết nối CSDL trạng thái (chỉ Worker/Relay dùng, không cấp cho Runtime).",
    )
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_always_eager: bool = False
    runtime_base_dir: str = Field(default="/tmp/uip-runtimes")
    diagnostic_timeout_seconds: float = Field(default=20.0, gt=0.0, le=60.0)
    job_timeout_seconds: float = Field(default=300.0, gt=0.0, le=3600.0)
    base_retry_delay_seconds: float = Field(default=2.0, gt=0.0)
    max_retry_delay_seconds: float = Field(default=60.0, gt=0.0)
    runtime_network_name: str = Field(default="none")

    @classmethod
    def from_env(cls) -> DataPlaneSettings:
        """Đọc cấu hình từ biến môi trường `UIP_*`."""
        return cls(
            database_url=os.environ.get(
                "UIP_DATABASE_URL",
                "sqlite+aiosqlite:///./uip_control_plane.db",
            ),
            redis_url=os.environ.get("UIP_REDIS_URL", "redis://localhost:6379/0"),
            celery_always_eager=(
                os.environ.get("UIP_CELERY_ALWAYS_EAGER", "false").lower() == "true"
            ),
            runtime_base_dir=os.environ.get("UIP_RUNTIME_BASE_DIR", "/tmp/uip-runtimes"),
            runtime_network_name=os.environ.get("UIP_RUNTIME_NETWORK", "none"),
        )
