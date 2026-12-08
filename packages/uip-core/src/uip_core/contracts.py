"""Các hợp đồng giao diện (`Protocol`) và kiểu dữ liệu kết quả chuẩn của `uip-core`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from uip_core.enums import ConnectorCapability, EngineCapability, JobState
from uip_core.records import IntegrationRecord


def _utc_now() -> datetime:
    """Trả về thời điểm UTC hiện tại có gắn múi giờ."""
    return datetime.now(UTC)


class _ContractModel(BaseModel):
    """Lớp cơ sở cho các đối tượng trao đổi kết quả giữa hợp đồng lõi và tầng thực thi."""

    model_config = ConfigDict(extra="forbid")


class ValidationResult(_ContractModel):
    """Kết quả kiểm tra hợp lệ cấu hình đầu nối hoặc định nghĩa Pipeline."""

    is_valid: bool
    errors: list[str] = Field(
        default_factory=list,
        description="Danh sách thông báo lỗi bằng Tiếng Việt nếu không hợp lệ.",
    )
    warnings: list[str] = Field(default_factory=list)


class ConnectionCheckResult(_ContractModel):
    """Kết quả kiểm tra kết nối (`verify_connection`) do Data Plane trả về."""

    ok: bool
    message: str = Field(description="Thông báo trạng thái kết nối bằng Tiếng Việt.")
    latency_ms: float | None = Field(default=None, ge=0.0)
    error_code: str | None = None
    details: dict[str, JsonValue] = Field(default_factory=dict)


class CursorState(_ContractModel):
    """Trạng thái con trỏ đọc tăng dần (incremental sync / pagination) có thể phục hồi."""

    values: dict[str, JsonValue] = Field(default_factory=dict)
    updated_at: datetime = Field(default_factory=_utc_now)


class ReadBatchResult(_ContractModel):
    """Kết quả một lô đọc dữ liệu từ `SourceConnector.read`."""

    records: list[IntegrationRecord] = Field(default_factory=list)
    next_cursor: CursorState | None = None
    has_more: bool = False


class DeliveryResult(_ContractModel):
    """Kết quả ghi dữ liệu từ `SinkConnector.write`."""

    written_count: int = Field(default=0, ge=0)
    skipped_count: int = Field(default=0, ge=0)
    failed_count: int = Field(default=0, ge=0)
    errors: list[str] = Field(default_factory=list)


class RuntimeContext(_ContractModel):
    """Ngữ cảnh thực thi được truyền cho `EngineAdapter` khi triển khai hoặc chạy job."""

    runtime_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    execution_dir: str = Field(
        min_length=1,
        description="Thư mục dữ liệu riêng biệt cấp phát cho runtime (single-writer).",
    )
    environment: dict[str, str] = Field(
        default_factory=dict,
        description="Biến môi trường cấu hình runtime (tuyệt đối không ghi ra log).",
    )
    timeout_seconds: int = Field(default=300, ge=1)


class EngineDeploymentResult(_ContractModel):
    """Kết quả triển khai định nghĩa Pipeline lên một `EngineAdapter`."""

    deployed: bool
    engine_type: str = Field(min_length=1)
    artifact_ref: str | None = None
    message: str = Field(description="Thông báo Tiếng Việt về kết quả triển khai.")


class EngineExecutionStatus(_ContractModel):
    """Trạng thái hiện hành của một lượt chạy trên `EngineAdapter`."""

    execution_id: str = Field(min_length=1)
    state: JobState
    records_read: int = Field(default=0, ge=0)
    records_written: int = Field(default=0, ge=0)
    message: str = ""
    error_code: str | None = None


class EngineHealthStatus(_ContractModel):
    """Trạng thái sức khỏe của `EngineAdapter`."""

    healthy: bool
    engine_type: str = Field(min_length=1)
    version: str = Field(min_length=1)
    message: str = Field(description="Mô tả trạng thái sức khỏe bằng Tiếng Việt.")


@runtime_checkable
class SourceConnector(Protocol):
    """Hợp đồng đồng bộ dành cho mọi đầu nối nguồn (`SOURCE`) trong UIP.

    Lưu ý:
        Giữ chữ ký đồng bộ theo quy chuẩn kiến trúc để đơn giản hóa phát triển và kiểm thử;
        chỉ khai báo các `ConnectorCapability` thực sự được cài đặt.
    """

    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        """Kiểm tra tính hợp lệ của cấu hình đầu nối nguồn."""
        ...

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra khả năng kết nối tới hệ thống nguồn (chạy trong Data Plane cô lập)."""
        ...

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Đọc một lô `IntegrationRecord` từ nguồn dữ liệu kèm con trỏ kế tiếp."""
        ...

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập `ConnectorCapability` mà đầu nối nguồn hỗ trợ."""
        ...


@runtime_checkable
class SinkConnector(Protocol):
    """Hợp đồng đồng bộ dành cho mọi đầu nối đích (`SINK`) trong UIP."""

    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        """Kiểm tra tính hợp lệ của cấu hình đầu nối đích."""
        ...

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra khả năng kết nối và quyền ghi tới hệ thống đích."""
        ...

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        """Ghi danh sách `IntegrationRecord` tới đích hỗ trợ idempotency khi có khóa."""
        ...

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập `ConnectorCapability` mà đầu nối đích hỗ trợ."""
        ...


@runtime_checkable
class EngineAdapter(Protocol):
    """Hợp đồng trừu tượng cho mọi Execution Engine (`obsei`, `mock`, engine tương lai)."""

    @property
    def engine_type(self) -> str:
        """Tên định danh duy nhất của execution engine."""
        ...

    def capabilities(self) -> set[EngineCapability]:
        """Trả về tập năng lực mà engine hỗ trợ."""
        ...

    def validate_definition(self, pipeline: BaseModel | Mapping[str, Any]) -> ValidationResult:
        """Kiểm tra định nghĩa Pipeline có tương thích với engine này hay không."""
        ...

    def deploy(
        self,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineDeploymentResult:
        """Chuẩn bị đặc tả thực thi (ví dụ `obsei.yaml`) cho Pipeline trên môi trường runtime."""
        ...

    def submit_execution(
        self,
        job_id: str,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineExecutionStatus:
        """Khởi chạy tác vụ thực thi Pipeline trên engine."""
        ...

    def get_execution_status(self, execution_id: str) -> EngineExecutionStatus:
        """Truy vấn trạng thái hiện tại của một lượt thực thi theo `execution_id`."""
        ...

    def cancel_execution(self, execution_id: str) -> EngineExecutionStatus:
        """Yêu cầu dừng êm một lượt thực thi đang chạy trên engine."""
        ...

    def health_check(self) -> EngineHealthStatus:
        """Kiểm tra tình trạng sẵn sàng của engine adapter."""
        ...


@runtime_checkable
class SecretProvider(Protocol):
    """Hợp đồng trừu tượng cung cấp thông tin bí mật tại thời điểm thực thi."""

    @property
    def provider_name(self) -> str:
        """Tên định danh của bộ cung cấp bí mật (ví dụ: `env`, `docker_secrets`)."""
        ...

    def resolve(self, secret_key: str, *, tenant_id: str, version: str = "latest") -> str:
        """Phân giải và trả về giá trị bí mật thô theo khóa và ngữ cảnh Tenant.

        Ngoại lệ:
            SecretResolutionError: Khi khóa bí mật không tồn tại hoặc không thuộc quyền truy cập.
        """
        ...

    def exists(self, secret_key: str, *, tenant_id: str) -> bool:
        """Kiểm tra khóa bí mật có tồn tại mà không làm lộ giá trị."""
        ...


@runtime_checkable
class TransformationStep(Protocol):
    """Hợp đồng cho bước chuyển đổi, lọc hoặc làm giàu `IntegrationRecord` độc lập với engine."""

    @property
    def name(self) -> str:
        """Tên định danh của bước chuyển đổi."""
        ...

    def transform(self, records: Sequence[IntegrationRecord]) -> list[IntegrationRecord]:
        """Biến đổi danh sách `IntegrationRecord` đầu vào thành danh sách đầu ra."""
        ...


@runtime_checkable
class Router(Protocol):
    """Hợp đồng định tuyến `IntegrationRecord` tới một hoặc nhiều đầu ra (`Sink`)."""

    def route(
        self,
        record: IntegrationRecord,
        available_sink_ids: Sequence[str],
    ) -> list[str]:
        """Xác định danh sách mã `ConnectorInstance` đích tiếp nhận bản ghi `record`."""
        ...
