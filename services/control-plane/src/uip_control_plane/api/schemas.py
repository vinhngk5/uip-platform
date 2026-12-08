"""Các DTO Pydantic v2 cho đầu vào/đầu ra REST API `/api/v1/*`."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from uip_core import ConnectorDirection

T = TypeVar("T")


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    """Cấu trúc phân trang chuẩn cho toàn bộ endpoint danh sách."""

    items: list[T]
    total: int
    page: int
    page_size: int


class LocalTokenRequest(ApiModel):
    subject: str = Field(min_length=1)
    tenant_id: str | None = None
    roles: list[str] = Field(min_length=1)
    is_service_account: bool = False


class TokenResponse(ApiModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


class ApiKeyCreateRequest(ApiModel):
    tenant_id: str | None = None
    name: str = Field(min_length=1)
    roles: list[str] = Field(default_factory=list)


class ApiKeyResponse(ApiModel):
    id: str
    tenant_id: str
    subject: str
    name: str
    key_prefix: str
    roles_json: list[str]
    is_revoked: bool
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyResponse):
    raw_key: str


class UserCreateRequest(ApiModel):
    tenant_id: str | None = None
    email: str = Field(min_length=3)
    display_name: str = Field(min_length=1)
    roles: list[str] = Field(min_length=1)
    is_service_account: bool = False


class UserResponse(ApiModel):
    id: str
    tenant_id: str | None
    email: str
    display_name: str
    is_service_account: bool
    is_active: bool
    roles_json: list[str]
    created_at: datetime


class TenantCreateRequest(ApiModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1)
    max_concurrent_jobs: int = Field(default=10, ge=1)


class TenantResponse(ApiModel):
    id: str
    slug: str
    name: str
    is_active: bool
    max_concurrent_jobs: int
    created_at: datetime


class WorkspaceCreateRequest(ApiModel):
    tenant_id: str | None = None
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    name: str = Field(min_length=1)
    description: str = ""


class WorkspaceResponse(ApiModel):
    id: str
    tenant_id: str
    slug: str
    name: str
    description: str
    is_active: bool
    created_at: datetime


class PluginRegisterRequest(ApiModel):
    manifest: dict[str, Any]
    artifact_uri: str = Field(min_length=1)
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class PluginVersionResponse(ApiModel):
    id: str
    plugin_id: str
    version: str
    artifact_uri: str
    artifact_sha256: str
    state: str
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime


class ConnectorDefinitionResponse(ApiModel):
    id: str
    plugin_version_id: str
    connector_id: str
    name: str
    version: str
    direction: str
    capabilities_json: list[str]
    supported_engines_json: list[str]


class ConnectorInstanceCreateRequest(ApiModel):
    tenant_id: str | None = None
    workspace_id: str
    connector_definition_id: str
    connection_id: str | None = None
    name: str = Field(min_length=1)
    direction: ConnectorDirection
    config: dict[str, Any] = Field(default_factory=dict)


class ConnectorInstanceResponse(ApiModel):
    id: str
    tenant_id: str
    workspace_id: str
    connector_definition_id: str
    connection_id: str | None
    name: str
    direction: str
    config_json: dict[str, Any]
    is_enabled: bool
    created_at: datetime


class SecretReferenceCreateRequest(ApiModel):
    tenant_id: str | None = None
    provider: str = Field(min_length=1)
    secret_key: str = Field(min_length=1)
    version: str = "latest"


class SecretReferenceResponse(ApiModel):
    """Chỉ trả metadata tham chiếu, tuyệt đối không trả giá trị bí mật thô."""

    id: str
    tenant_id: str
    provider: str
    secret_key: str
    version: str
    created_at: datetime


class ConnectionCreateRequest(ApiModel):
    tenant_id: str | None = None
    workspace_id: str
    name: str = Field(min_length=1)
    connector_definition_id: str
    endpoint_config: dict[str, Any] = Field(default_factory=dict)
    secret_ref_ids: list[str] = Field(default_factory=list)


class ConnectionResponse(ApiModel):
    id: str
    tenant_id: str
    workspace_id: str
    name: str
    connector_definition_id: str
    endpoint_config_json: dict[str, Any]
    secret_ref_ids_json: list[str]
    is_enabled: bool
    last_verified_at: datetime | None
    last_health_status: str
    created_at: datetime


class DiagnosticTaskResponse(ApiModel):
    id: str
    tenant_id: str
    workspace_id: str
    connection_id: str
    task_type: str
    status: str
    result_ok: bool | None
    result_message: str | None
    error_code: str | None
    created_at: datetime


class PipelineCreateRequest(ApiModel):
    tenant_id: str | None = None
    workspace_id: str
    name: str = Field(min_length=1)
    target_engine: str = "obsei"
    definition_payload: dict[str, Any] = Field(default_factory=dict)
    schedule_cron: str | None = None


class PipelineResponse(ApiModel):
    id: str
    tenant_id: str
    workspace_id: str
    name: str
    version: int
    state: str
    target_engine: str
    definition_json: dict[str, Any]
    schedule_cron: str | None
    created_at: datetime


class ExecutionJobResponse(ApiModel):
    id: str
    tenant_id: str
    workspace_id: str
    pipeline_id: str
    pipeline_version: int
    engine_type: str
    idempotency_key: str
    state: str
    retry_count: int
    created_at: datetime


class ExecutionAttemptResponse(ApiModel):
    id: str
    job_id: str
    tenant_id: str
    attempt_number: int
    worker_id: str | None
    runtime_id: str | None
    state: str
    records_read: int
    records_written: int
    exit_code: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime


class EngineRegisterRequest(ApiModel):
    engine_type: str
    name: str
    version: str
    capabilities: list[str] = Field(default_factory=list)
    supported_connector_capabilities: list[str] = Field(default_factory=list)
    is_active: bool = True


class EngineResponse(ApiModel):
    engine_type: str
    name: str
    version: str
    capabilities_json: list[str]
    is_active: bool


class RuntimeRegisterRequest(ApiModel):
    engine_type: str
    image_repository: str
    image_tag: str
    image_digest: str
    included_plugins: list[str] = Field(default_factory=list)
    cpu_limit: float = 1.0
    memory_limit_mb: int = 512
    is_approved: bool = False


class RuntimeResponse(ApiModel):
    id: str
    engine_type: str
    image_repository: str
    image_tag: str
    image_digest: str
    included_plugins_json: list[str]
    cpu_limit: float
    memory_limit_mb: int
    is_approved: bool
    created_at: datetime


class WorkerHeartbeatRequest(ApiModel):
    worker_id: str | None = None
    hostname: str = Field(min_length=1)
    queues: list[str] = Field(default_factory=list)
    active_jobs: int = Field(default=0, ge=0)


class WorkerResponse(ApiModel):
    id: str
    hostname: str
    queues_json: list[str]
    status: str
    active_jobs: int
    last_heartbeat_at: datetime


class AuditEventResponse(ApiModel):
    id: str
    tenant_id: str | None
    actor_id: str
    resource: str
    resource_id: str | None
    action: str
    result: str
    occurred_at: datetime
