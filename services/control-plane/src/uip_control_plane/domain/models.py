"""Các mô hình miền nội bộ đặc thù của Control Plane (Outbox, Diagnostic, Auth)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue
from uip_core import SystemRole


class AuthPrincipal(BaseModel):
    """Danh tính đã được xác thực sau khi qua JWT/JWKS hoặc API Key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str = Field(min_length=1)
    tenant_id: str | None = None
    roles: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()
    auth_method: str = "jwt"
    is_service_account: bool = False

    @property
    def is_platform_admin(self) -> bool:
        """Kiểm tra chủ thể có vai trò quản trị toàn nền tảng hay không."""
        return SystemRole.PLATFORM_ADMIN.value in self.roles

    def has_permission(self, permission: str) -> bool:
        """Kiểm tra chủ thể có quyền `permission` hay không."""
        return permission in self.permissions


class OutboxEvent(BaseModel):
    """Sự kiện hộp thư đi giao dịch (Transactional Outbox) chờ Data Plane phát hành."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: f"obx_{uuid4().hex}")
    tenant_id: str | None = None
    aggregate_type: str
    aggregate_id: str
    event_type: str
    payload: dict[str, JsonValue] = Field(default_factory=dict)
    status: str = "PENDING"
    trace_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    published_at: datetime | None = None


class DiagnosticTask(BaseModel):
    """Tác vụ chẩn đoán ngắn hạn (Ephemeral Diagnostic Task) cho `verify_connection`."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: f"dgn_{uuid4().hex}")
    tenant_id: str
    workspace_id: str
    connection_id: str
    task_type: str = "verify_connection"
    status: str = "PENDING"
    result_ok: bool | None = None
    result_message: str | None = None
    error_code: str | None = None
    details: dict[str, JsonValue] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
