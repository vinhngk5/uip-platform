"""Mô hình bản ghi dữ liệu chuẩn hóa (`IntegrationRecord`) và tham chiếu tệp lớn."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator


def _utc_now() -> datetime:
    """Trả về thời điểm UTC hiện tại có gắn múi giờ (timezone-aware)."""
    return datetime.now(UTC)


def _ensure_timezone_aware(value: datetime, field_name: str) -> datetime:
    """Bảo đảm mọi mốc thời gian trong lõi UIP đều phải có thông tin múi giờ."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"Trường '{field_name}' bắt buộc phải có múi giờ (timezone-aware).")
    return value


class ArtifactReference(BaseModel):
    """Tham chiếu tới tệp hoặc payload kích thước lớn được lưu ngoài kho dữ liệu chính.

    Mục đích:
        Giữ `IntegrationRecord` gọn nhẹ khi truyền qua hàng đợi/adapter bằng cách lưu
        dữ liệu nhị phân hoặc tệp lớn trên MinIO/S3 và chỉ gắn con trỏ tại đây.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    uri: str = Field(min_length=1, description="Đường dẫn URI của artifact (ví dụ s3://...).")
    storage_backend: str = Field(
        default="s3",
        min_length=1,
        description="Loại kho lưu trữ đối tượng (s3, minio, local_isolated).",
    )
    content_type: str = Field(
        default="application/octet-stream",
        min_length=1,
        description="Định dạng MIME của nội dung artifact.",
    )
    size_bytes: int = Field(ge=0, description="Kích thước tệp tính theo byte.")
    sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="Mã băm SHA-256 dạng thập lục phân chữ thường để kiểm tra toàn vẹn.",
    )


class IntegrationRecord(BaseModel):
    """Bản ghi dữ liệu chuẩn hóa trung lập với Execution Engine của nền tảng UIP.

    Mục đích:
        Lưu giữ trung thực dữ liệu thu thập từ các nguồn khác nhau dưới dạng JSON tương thích,
        hỗ trợ tiến hóa schema, truy vết đa người thuê (`tenant_id`, `workspace_id`,
        `connection_id`, `trace_id`) và tách biệt hoàn toàn khỏi mô hình nội bộ của Obsei.

    Lưu ý:
        Mọi mốc thời gian (`event_time`, `ingested_at`) đều bắt buộc có múi giờ (timezone-aware).
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(
        default_factory=lambda: f"rec_{uuid4().hex}",
        min_length=1,
        description="Định danh duy nhất của bản ghi trong UIP.",
    )
    tenant_id: str = Field(min_length=1, description="Mã định danh Tenant sở hữu bản ghi.")
    workspace_id: str = Field(min_length=1, description="Mã định danh Workspace sở hữu bản ghi.")
    connection_id: str = Field(
        min_length=1,
        description="Định danh Connection (hoặc kết nối hiệu lực) tạo ra bản ghi.",
    )
    source_id: str = Field(min_length=1, description="Định danh ConnectorInstance nguồn.")
    external_id: str = Field(
        min_length=1,
        description="Định danh nguyên bản từ hệ thống nguồn để đảm bảo tính lũy đẳng.",
    )
    event_type: str = Field(min_length=1, description="Loại sự kiện hoặc loại thực thể dữ liệu.")
    event_time: datetime = Field(description="Thời điểm phát sinh sự kiện ở hệ thống nguồn.")
    ingested_at: datetime = Field(
        default_factory=_utc_now,
        description="Thời điểm UIP tiếp nhận bản ghi.",
    )
    payload: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="Dữ liệu chính tương thích JSON, bảo toàn thông tin gốc.",
    )
    schema_version: str = Field(
        default="1.0",
        min_length=1,
        description="Phiên bản lược đồ của IntegrationRecord.",
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
        description="Siêu dữ liệu bổ sung (không chứa giá trị bí mật thô).",
    )
    trace_id: str | None = Field(
        default=None,
        description="Mã truy vết phân tán OpenTelemetry xuyên suốt Control/Data Plane.",
    )
    artifact_ref: ArtifactReference | None = Field(
        default=None,
        description="Tham chiếu tới payload/tệp kích thước lớn trên MinIO/S3 (nếu có).",
    )

    @field_validator("event_time")
    @classmethod
    def _validate_event_time(cls, value: datetime) -> datetime:
        return _ensure_timezone_aware(value, "event_time")

    @field_validator("ingested_at")
    @classmethod
    def _validate_ingested_at(cls, value: datetime) -> datetime:
        return _ensure_timezone_aware(value, "ingested_at")
