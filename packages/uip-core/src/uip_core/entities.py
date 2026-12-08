"""Các thực thể miền cốt lõi của nền tảng Universal Integration Platform (UIP)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from uip_core.enums import (
    AttemptState,
    AuditResult,
    ConnectorCapability,
    ConnectorDirection,
    EngineCapability,
    JobState,
    PipelineState,
    PluginState,
)
from uip_core.manifest import PluginManifest
from uip_core.records import IntegrationRecord
from uip_core.state_machines import (
    validate_job_transition,
    validate_pipeline_transition,
    validate_plugin_transition,
)

__all__ = [
    "AuditEvent",
    "Connection",
    "ConnectorDefinition",
    "ConnectorInstance",
    "ExecutionAttempt",
    "ExecutionEngine",
    "ExecutionJob",
    "IntegrationRecord",
    "Permission",
    "PipelineDefinition",
    "Plugin",
    "PluginVersion",
    "Role",
    "Runtime",
    "SecretReference",
    "Tenant",
    "User",
    "Worker",
    "Workspace",
]


def _utc_now() -> datetime:
    """Trả về thời điểm UTC hiện tại có gắn múi giờ."""
    return datetime.now(UTC)


def _new_id(prefix: str) -> str:
    """Sinh mã định danh duy nhất có tiền tố theo loại thực thể."""
    return f"{prefix}_{uuid4().hex}"


class _DomainEntity(BaseModel):
    """Lớp cơ sở cho các thực thể miền trong UIP."""

    model_config = ConfigDict(extra="forbid")


class Tenant(_DomainEntity):
    """Đơn vị cô lập dữ liệu và hạn mức tài nguyên cao nhất trong nền tảng."""

    id: str = Field(default_factory=lambda: _new_id("tnt"), min_length=1)
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1, description="Tên hiển thị của Tenant.")
    is_active: bool = True
    max_concurrent_jobs: int = Field(default=10, ge=1)
    created_at: datetime = Field(default_factory=_utc_now)


class Workspace(_DomainEntity):
    """Không gian làm việc logic thuộc một `Tenant`, chứa kết nối và pipeline."""

    id: str = Field(default_factory=lambda: _new_id("wsp"), min_length=1)
    tenant_id: str = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1, description="Tên hiển thị của Workspace.")
    description: str = ""
    is_active: bool = True
    created_at: datetime = Field(default_factory=_utc_now)


class Permission(_DomainEntity):
    """Quyền nguyên tử theo tài nguyên và hành động (ví dụ: `plugin:approve`)."""

    code: str = Field(pattern=r"^[a-z]+:[a-z_]+$")
    description: str = Field(min_length=1, description="Mô tả ý nghĩa quyền bằng Tiếng Việt.")


class Role(_DomainEntity):
    """Vai trò RBAC gắn tập quyền cho người dùng trong phạm vi Platform hoặc Tenant."""

    id: str = Field(default_factory=lambda: _new_id("rol"), min_length=1)
    tenant_id: str | None = Field(
        default=None,
        description="Nếu là None thì là vai trò cấp toàn nền tảng (Platform Role).",
    )
    name: str = Field(min_length=1)
    permissions: set[str] = Field(default_factory=set)
    is_system: bool = False


class User(_DomainEntity):
    """Danh tính người dùng hoặc tài khoản dịch vụ trong UIP."""

    id: str = Field(default_factory=lambda: _new_id("usr"), min_length=1)
    tenant_id: str | None = None
    email: str = Field(min_length=3)
    display_name: str = Field(min_length=1)
    oidc_subject: str | None = None
    is_service_account: bool = False
    is_active: bool = True
    roles: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utc_now)


class Plugin(_DomainEntity):
    """Thực thể đại diện cho một gói Plugin đã đăng ký trong hệ thống."""

    id: str = Field(default_factory=lambda: _new_id("plg"), min_length=1)
    plugin_id: str = Field(pattern=r"^[a-z][a-z0-9.-]*$")
    name: str = Field(min_length=1)
    author: str = Field(min_length=1)
    description: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=_utc_now)


class PluginVersion(_DomainEntity):
    """Phiên bản cụ thể của một Plugin kèm artifact SHA-256 và máy trạng thái 8 bước."""

    id: str = Field(default_factory=lambda: _new_id("plv"), min_length=1)
    plugin_id: str = Field(pattern=r"^[a-z][a-z0-9.-]*$")
    version: str = Field(min_length=1)
    manifest: PluginManifest
    artifact_uri: str = Field(min_length=1)
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    state: PluginState = PluginState.DISCOVERED
    approved_by: str | None = None
    approved_at: datetime | None = None
    created_at: datetime = Field(default_factory=_utc_now)

    def transition_to(
        self,
        target: PluginState,
        *,
        actor_id: str | None = None,
    ) -> PluginVersion:
        """Chuyển đổi trạng thái `PluginVersion` theo đúng máy trạng thái 8 bước.

        Tham số:
            target: Trạng thái đích mong muốn.
            actor_id: Mã định danh người thực hiện phê duyệt (dùng khi chuyển sang `APPROVED`).

        Giá trị trả về:
            Bản sao `PluginVersion` mới với trạng thái đã cập nhật.

        Ngoại lệ:
            InvalidPluginTransitionError: Khi chuyển đổi trái với quy định vòng đời Plugin.
        """
        validated = validate_plugin_transition(self.state, target)
        updates: dict[str, Any] = {"state": validated}
        if validated == PluginState.APPROVED:
            updates["approved_by"] = actor_id
            updates["approved_at"] = _utc_now()
        return self.model_copy(update=updates)


class ConnectorDefinition(_DomainEntity):
    """Đặc tả kỹ thuật chỉ đọc của một loại đầu nối do `PluginVersion` cung cấp."""

    id: str = Field(default_factory=lambda: _new_id("cdf"), min_length=1)
    plugin_version_id: str = Field(min_length=1)
    connector_id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    direction: ConnectorDirection
    capabilities: set[ConnectorCapability] = Field(min_length=1)
    configuration_schema: dict[str, Any] = Field(default_factory=dict)
    authentication_types: list[str] = Field(default_factory=list)
    supported_engines: list[str] = Field(min_length=1)


class SecretReference(_DomainEntity):
    """Tham chiếu tới thông tin bí mật trong `SecretProvider`; tuyệt đối không chứa secret thô."""

    id: str = Field(default_factory=lambda: _new_id("sec"), min_length=1)
    tenant_id: str = Field(min_length=1)
    provider: str = Field(min_length=1, description="Tên SecretProvider (env, docker_secrets...).")
    secret_key: str = Field(min_length=1, description="Khóa định danh trong SecretProvider.")
    version: str = Field(default="latest", min_length=1)
    created_at: datetime = Field(default_factory=_utc_now)


class Connection(_DomainEntity):
    """Cấu hình kết nối tái sử dụng thuộc một `Workspace`, gắn endpoint và `SecretReference`."""

    id: str = Field(default_factory=lambda: _new_id("cnn"), min_length=1)
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    connector_definition_id: str = Field(min_length=1)
    endpoint_config: dict[str, JsonValue] = Field(default_factory=dict)
    secret_ref_ids: list[str] = Field(default_factory=list)
    is_enabled: bool = True
    last_verified_at: datetime | None = None
    last_health_status: str = "UNKNOWN"
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)


class ConnectorInstance(_DomainEntity):
    """Đầu vào hoặc đầu ra cụ thể gắn với `ConnectorDefinition` và `Connection` trong Pipeline."""

    id: str = Field(default_factory=lambda: _new_id("cin"), min_length=1)
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    connector_definition_id: str = Field(min_length=1)
    connection_id: str | None = Field(
        default=None,
        description="Tham chiếu tới Connection dùng chung trong Workspace (nếu cần xác thực).",
    )
    name: str = Field(min_length=1)
    direction: ConnectorDirection
    config: dict[str, JsonValue] = Field(default_factory=dict)
    is_enabled: bool = True
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)


class PipelineDefinition(_DomainEntity):
    """Định nghĩa Pipeline tích hợp trung lập với Engine, có phiên bản và vòng đời 6 bước."""

    id: str = Field(default_factory=lambda: _new_id("pip"), min_length=1)
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    state: PipelineState = PipelineState.DRAFT
    target_engine: str = Field(default="obsei", min_length=1)
    inputs: list[ConnectorInstance] = Field(min_length=1)
    outputs: list[ConnectorInstance] = Field(default_factory=list)
    transformations: list[dict[str, JsonValue]] = Field(default_factory=list)
    processing_components: list[dict[str, JsonValue]] = Field(default_factory=list)
    routing_rules: list[dict[str, JsonValue]] = Field(default_factory=list)
    engine_requirements: set[EngineCapability] = Field(default_factory=set)
    engine_extensions: dict[str, JsonValue] = Field(default_factory=dict)
    schedule_cron: str | None = None
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)

    def transition_to(self, target: PipelineState) -> PipelineDefinition:
        """Chuyển đổi trạng thái `PipelineDefinition` theo đúng vòng đời 6 bước.

        Tham số:
            target: Trạng thái đích mong muốn.

        Giá trị trả về:
            Bản sao `PipelineDefinition` mới với trạng thái và `updated_at` được cập nhật.

        Ngoại lệ:
            InvalidPipelineTransitionError: Khi chuyển đổi vi phạm quy định vòng đời Pipeline.
        """
        validated = validate_pipeline_transition(self.state, target)
        return self.model_copy(update={"state": validated, "updated_at": _utc_now()})


class ExecutionEngine(_DomainEntity):
    """Khai báo một bộ máy thực thi được đăng ký trong hệ thống (ví dụ `obsei`, `mock`)."""

    engine_type: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    capabilities: set[EngineCapability] = Field(default_factory=set)
    supported_connector_capabilities: set[ConnectorCapability] = Field(default_factory=set)
    is_active: bool = True


class Runtime(_DomainEntity):
    """Phiên bản môi trường thực thi cô lập (Docker image + SHA-256 digest nằm trong allowlist)."""

    id: str = Field(default_factory=lambda: _new_id("rtm"), min_length=1)
    engine_type: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    image_repository: str = Field(min_length=1)
    image_tag: str = Field(min_length=1)
    image_digest: str = Field(
        pattern=r"^sha256:[0-9a-f]{64}$",
        description="Mã băm SHA-256 bất biến của container image.",
    )
    included_plugins: list[str] = Field(default_factory=list)
    cpu_limit: float = Field(default=1.0, gt=0.0)
    memory_limit_mb: int = Field(default=512, ge=64)
    is_approved: bool = False
    created_at: datetime = Field(default_factory=_utc_now)


class Worker(_DomainEntity):
    """Tiến trình worker thuộc Data Plane tham gia tiêu thụ và điều phối tác vụ."""

    id: str = Field(default_factory=lambda: _new_id("wrk"), min_length=1)
    hostname: str = Field(min_length=1)
    queues: list[str] = Field(default_factory=list)
    status: str = "ONLINE"
    active_jobs: int = Field(default=0, ge=0)
    last_heartbeat_at: datetime = Field(default_factory=_utc_now)


class ExecutionJob(_DomainEntity):
    """Tác vụ thực thi Pipeline được gắn cứng `pipeline_version` tại thời điểm gửi lệnh."""

    id: str = Field(default_factory=lambda: _new_id("job"), min_length=1)
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    pipeline_id: str = Field(min_length=1)
    pipeline_version: int = Field(ge=1)
    engine_type: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    state: JobState = JobState.CREATED
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=0)
    trace_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=_utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def transition_to(
        self,
        target: JobState,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> ExecutionJob:
        """Chuyển đổi trạng thái `ExecutionJob` theo đúng vòng đời 7 bước.

        Tham số:
            target: Trạng thái đích mong muốn.
            error_code: Mã lỗi Tiếng Anh IN HOA khi chuyển sang `FAILED` hoặc `RETRYING`.
            error_message: Thông báo lỗi Tiếng Việt khi gặp sự cố.

        Giá trị trả về:
            Bản sao `ExecutionJob` mới đã cập nhật trạng thái và mốc thời gian tương ứng.

        Ngoại lệ:
            InvalidJobTransitionError: Khi chuyển đổi trái với đồ thị vòng đời Job.
        """
        validated = validate_job_transition(self.state, target)
        updates: dict[str, Any] = {"state": validated}
        now = _utc_now()
        if validated == JobState.RUNNING and self.started_at is None:
            updates["started_at"] = now
        if validated in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED):
            updates["finished_at"] = now
        if validated == JobState.RETRYING:
            updates["retry_count"] = self.retry_count + 1
        if error_code is not None:
            updates["error_code"] = error_code
        if error_message is not None:
            updates["error_message"] = error_message
        return self.model_copy(update=updates)


class ExecutionAttempt(_DomainEntity):
    """Bản ghi chi tiết cho mỗi lần thử thực thi của một `ExecutionJob`."""

    id: str = Field(default_factory=lambda: _new_id("att"), min_length=1)
    job_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    attempt_number: int = Field(ge=1)
    worker_id: str | None = None
    runtime_id: str | None = None
    state: AttemptState = AttemptState.PENDING
    records_read: int = Field(default=0, ge=0)
    records_written: int = Field(default=0, ge=0)
    exit_code: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime = Field(default_factory=_utc_now)
    finished_at: datetime | None = None


class AuditEvent(_DomainEntity):
    """Nhật ký kiểm toán bất biến ghi nhận mọi thao tác nhạy cảm trên nền tảng."""

    id: str = Field(default_factory=lambda: _new_id("aud"), min_length=1)
    tenant_id: str | None = None
    actor_id: str = Field(min_length=1)
    resource: str = Field(min_length=1)
    resource_id: str | None = None
    action: str = Field(min_length=1)
    result: AuditResult
    trace_id: str | None = None
    details: dict[str, JsonValue] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=_utc_now)
