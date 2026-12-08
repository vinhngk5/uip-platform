"""Các lược đồ cấu hình Pydantic v2 cho 7 đầu nối trong `uip-plugin-builtin-core`."""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from uip_plugin_sdk import validate_safe_path, validate_safe_url

_SQL_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _check_sql_identifier(value: str, label: str) -> str:
    """Kiểm tra tên bảng/cột SQL chỉ chứa ký tự định danh an toàn chống SQL injection."""
    if _SQL_IDENTIFIER_RE.fullmatch(value) is None:
        raise ValueError(
            f"Tên {label} '{value}' không hợp lệ; chỉ cho phép chữ cái, chữ số và dấu gạch dưới."
        )
    return value


class _StrictConfig(BaseModel):
    """Lớp cơ sở từ chối mọi khóa cấu hình lạ để tránh sai lệch âm thầm."""

    model_config = ConfigDict(extra="forbid")


class _WorkspaceSourceDefaults(_StrictConfig):
    """Thông số định danh ngữ cảnh mặc định để khởi tạo `IntegrationRecord`."""

    tenant_id: str = Field(default="tnt_default", min_length=1)
    workspace_id: str = Field(default="wsp_default", min_length=1)
    connection_id: str = Field(default="cnn_local", min_length=1)
    source_id: str = Field(default="cin_local", min_length=1)
    event_type: str = Field(default="record.ingested", min_length=1)


class CsvSourceConfig(_WorkspaceSourceDefaults):
    """Cấu hình cho đầu nối nguồn `csv-source`."""

    base_dir: str = Field(min_length=1, description="Thư mục gốc được phép đọc tệp.")
    file_path: str = Field(min_length=1, description="Đường dẫn tệp CSV nằm trong base_dir.")
    delimiter: str = Field(default=",", min_length=1, max_length=1)
    encoding: str = Field(default="utf-8", min_length=1)
    id_column: str | None = Field(default=None)

    @model_validator(mode="after")
    def _validate_path(self) -> Self:
        validate_safe_path(self.file_path, self.base_dir)
        return self


class JsonSourceConfig(_WorkspaceSourceDefaults):
    """Cấu hình cho đầu nối nguồn `json-source` (hỗ trợ JSON array và JSONL)."""

    base_dir: str = Field(min_length=1)
    file_path: str = Field(min_length=1)
    format: Literal["auto", "json", "jsonl"] = "auto"
    id_field: str = Field(default="id", min_length=1)
    encoding: str = Field(default="utf-8", min_length=1)

    @model_validator(mode="after")
    def _validate_path(self) -> Self:
        validate_safe_path(self.file_path, self.base_dir)
        return self


class RestApiSourceConfig(_WorkspaceSourceDefaults):
    """Cấu hình cho đầu nối nguồn `rest-api-source`."""

    base_url: str = Field(min_length=1, description="URL gốc của REST API.")
    endpoint_path: str = Field(default="/", min_length=1)
    items_key: str | None = Field(
        default="items",
        description="Tên khóa chứa danh sách bản ghi nếu API trả về object JSON.",
    )
    id_field: str = Field(default="id", min_length=1)
    page_param: str = Field(default="page", min_length=1)
    page_size_param: str = Field(default="limit", min_length=1)
    default_limit: int = Field(default=50, ge=1, le=1000)
    auth_type: Literal["none", "bearer", "api_key"] = "none"
    secret_key_name: str = Field(default="api_token", min_length=1)
    api_key_header: str = Field(default="X-API-Key", min_length=1)
    allow_private_network: bool = Field(
        default=False,
        description="Chỉ bật khi chính sách tenant cho phép gọi mạng nội bộ.",
    )
    timeout_seconds: float = Field(default=15.0, gt=0.0, le=120.0)

    @model_validator(mode="after")
    def _validate_url(self) -> Self:
        validate_safe_url(self.base_url, allow_private_network=self.allow_private_network)
        return self


class SqlSourceConfig(_WorkspaceSourceDefaults):
    """Cấu hình cho đầu nối nguồn `sql-source` (SQLite)."""

    base_dir: str = Field(min_length=1)
    db_path: str = Field(min_length=1)
    table_name: str = Field(min_length=1)
    cursor_column: str = Field(default="id", min_length=1)
    id_column: str = Field(default="id", min_length=1)
    columns: list[str] = Field(default_factory=list)

    @field_validator("table_name", "cursor_column", "id_column")
    @classmethod
    def _validate_identifiers(cls, value: str) -> str:
        return _check_sql_identifier(value, "bảng/cột SQL")

    @field_validator("columns")
    @classmethod
    def _validate_columns(cls, values: list[str]) -> list[str]:
        return [_check_sql_identifier(col, "cột SQL") for col in values]

    @model_validator(mode="after")
    def _validate_path(self) -> Self:
        validate_safe_path(self.db_path, self.base_dir)
        return self


class JsonlSinkConfig(_StrictConfig):
    """Cấu hình cho đầu nối đích `jsonl-sink`."""

    base_dir: str = Field(min_length=1)
    file_path: str = Field(min_length=1)
    encoding: str = Field(default="utf-8", min_length=1)
    create_dirs: bool = True

    @model_validator(mode="after")
    def _validate_path(self) -> Self:
        validate_safe_path(self.file_path, self.base_dir)
        return self


class WebhookSinkConfig(_StrictConfig):
    """Cấu hình cho đầu nối đích `webhook-sink`."""

    url: str = Field(min_length=1)
    auth_type: Literal["none", "bearer", "api_key"] = "none"
    secret_key_name: str = Field(default="webhook_secret", min_length=1)
    api_key_header: str = Field(default="X-Webhook-Token", min_length=1)
    allow_private_network: bool = False
    timeout_seconds: float = Field(default=15.0, gt=0.0, le=120.0)

    @model_validator(mode="after")
    def _validate_url(self) -> Self:
        validate_safe_url(self.url, allow_private_network=self.allow_private_network)
        return self


class SqlSinkConfig(_StrictConfig):
    """Cấu hình cho đầu nối đích `sql-sink` (SQLite)."""

    base_dir: str = Field(min_length=1)
    db_path: str = Field(min_length=1)
    table_name: str = Field(min_length=1)

    @field_validator("table_name")
    @classmethod
    def _validate_table_name(cls, value: str) -> str:
        return _check_sql_identifier(value, "bảng SQL")

    @model_validator(mode="after")
    def _validate_path(self) -> Self:
        validate_safe_path(self.db_path, self.base_dir)
        return self
