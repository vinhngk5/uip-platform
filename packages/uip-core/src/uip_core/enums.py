"""Các kiểu liệt kê (Enums) chuẩn hóa cho năng lực, trạng thái và phân quyền trong UIP."""

from __future__ import annotations

from enum import StrEnum


class ConnectorCapability(StrEnum):
    """Danh mục năng lực mà một đầu nối (`SourceConnector` hoặc `SinkConnector`) có thể hỗ trợ."""

    PAGINATION = "PAGINATION"
    INCREMENTAL_SYNC = "INCREMENTAL_SYNC"
    STREAMING = "STREAMING"
    BATCH_READ = "BATCH_READ"
    BATCH_WRITE = "BATCH_WRITE"
    WEBHOOK_INGESTION = "WEBHOOK_INGESTION"
    CONNECTION_TEST = "CONNECTION_TEST"
    SCHEMA_DISCOVERY = "SCHEMA_DISCOVERY"
    IDEMPOTENT_DELIVERY = "IDEMPOTENT_DELIVERY"
    RATE_LIMIT_AWARENESS = "RATE_LIMIT_AWARENESS"


class ConnectorDirection(StrEnum):
    """Phân loại hướng dữ liệu của đầu nối: đọc vào (SOURCE) hoặc ghi ra (SINK)."""

    SOURCE = "SOURCE"
    SINK = "SINK"


class EngineCapability(StrEnum):
    """Danh mục năng lực mà một `ExecutionEngine` cung cấp cho Pipeline."""

    PII_REDACTION = "PII_REDACTION"
    AUTHOR_PSEUDONYMIZATION = "AUTHOR_PSEUDONYMIZATION"
    CONDITIONAL_ROUTING = "CONDITIONAL_ROUTING"
    INCREMENTAL_CURSOR = "INCREMENTAL_CURSOR"
    LLM_ENRICHMENT = "LLM_ENRICHMENT"
    ENCRYPTED_LOCAL_STORE = "ENCRYPTED_LOCAL_STORE"
    EPHEMERAL_DIAGNOSTICS = "EPHEMERAL_DIAGNOSTICS"
    BATCH_PROCESSING = "BATCH_PROCESSING"
    STREAMING_PROCESSING = "STREAMING_PROCESSING"


class PluginState(StrEnum):
    """Vòng đời 8 trạng thái chặt chẽ của phiên bản Plugin (`PluginVersion`)."""

    DISCOVERED = "DISCOVERED"
    VALIDATED = "VALIDATED"
    APPROVED = "APPROVED"
    INSTALLED = "INSTALLED"
    ENABLED = "ENABLED"
    DISABLED = "DISABLED"
    DEPRECATED = "DEPRECATED"
    REMOVED = "REMOVED"


class PipelineState(StrEnum):
    """Vòng đời 6 trạng thái của định nghĩa Pipeline (`PipelineDefinition`)."""

    DRAFT = "DRAFT"
    VALIDATED = "VALIDATED"
    DEPLOYED = "DEPLOYED"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    RETIRED = "RETIRED"


class JobState(StrEnum):
    """Vòng đời 7 trạng thái của tác vụ thực thi (`ExecutionJob`)."""

    CREATED = "CREATED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RETRYING = "RETRYING"


class AttemptState(StrEnum):
    """Trạng thái của từng lần thử thực thi (`ExecutionAttempt`)."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class AuditResult(StrEnum):
    """Kết quả ghi nhận trong nhật ký kiểm toán (`AuditEvent`)."""

    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"


class SystemRole(StrEnum):
    """Các vai trò RBAC chuẩn của nền tảng UIP."""

    PLATFORM_ADMIN = "PLATFORM_ADMIN"
    TENANT_ADMIN = "TENANT_ADMIN"
    DEVELOPER = "DEVELOPER"
    OPERATOR = "OPERATOR"
    VIEWER = "VIEWER"
