"""Các lớp cơ sở và tiện ích đóng gói Plugin & Connector trong `uip-plugin-sdk`."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    ConnectorConfigError,
    ConnectorDirection,
    CursorState,
    DeliveryResult,
    IntegrationRecord,
    PluginManifest,
    ReadBatchResult,
    SinkConnector,
    SourceConnector,
    ValidationResult,
)

TConfig = TypeVar("TConfig", bound=BaseModel)


def validate_pydantic_config(
    model_cls: type[TConfig],
    config: BaseModel | Mapping[str, Any],
) -> tuple[TConfig | None, ValidationResult]:
    """Xác thực cấu hình đầu nối bằng mô hình Pydantic v2 và trả về `ValidationResult` Tiếng Việt.

    Tham số:
        model_cls: Lớp Pydantic mô tả lược đồ cấu hình của connector.
        config: Đối tượng cấu hình dạng dict hoặc BaseModel.

    Giá trị trả về:
        Cặp `(instance_hoặc_None, ValidationResult)`.
    """
    raw: Any = config.model_dump() if isinstance(config, BaseModel) else dict(config)
    try:
        parsed = model_cls.model_validate(raw)
    except ConnectorConfigError as exc:
        return None, ValidationResult(is_valid=False, errors=[exc.message])
    except PydanticValidationError as exc:
        errors = [
            f"Trường '{'.'.join(str(part) for part in err['loc']) or 'root'}': {err['msg']}"
            for err in exc.errors()
        ]
        return None, ValidationResult(is_valid=False, errors=errors)
    return parsed, ValidationResult(is_valid=True)


def parse_config_or_raise(
    model_cls: type[TConfig],
    config: BaseModel | Mapping[str, Any],
) -> TConfig:
    """Phân tích cấu hình theo `model_cls` và ném `ConnectorConfigError` nếu không hợp lệ."""
    parsed, result = validate_pydantic_config(model_cls, config)
    if parsed is None or not result.is_valid:
        raise ConnectorConfigError(
            message="Cấu hình đầu nối không hợp lệ: " + "; ".join(result.errors),
            details={"errors": result.errors},
        )
    return parsed


class BaseSourceConnector(ABC):
    """Lớp cơ sở tiện ích cho các nhà phát triển `SourceConnector`.

    Mục đích:
        Chuẩn hóa bước kiểm tra cấu hình bằng Pydantic (`config_model`) và ép buộc
        lớp con triển khai đồng bộ các phương thức `verify_connection`, `read`, `capabilities`.
    """

    config_model: ClassVar[type[BaseModel]]

    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        """Kiểm tra tính hợp lệ cấu hình đầu nối nguồn theo `config_model`."""
        _, result = validate_pydantic_config(self.config_model, config)
        return result

    @abstractmethod
    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra kết nối thực tế tới hệ thống nguồn."""

    @abstractmethod
    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Đọc một lô `IntegrationRecord` từ nguồn."""

    @abstractmethod
    def capabilities(self) -> set[ConnectorCapability]:
        """Khai báo tập `ConnectorCapability` mà đầu nối nguồn thực sự hỗ trợ."""


class BaseSinkConnector(ABC):
    """Lớp cơ sở tiện ích cho các nhà phát triển `SinkConnector`."""

    config_model: ClassVar[type[BaseModel]]

    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        """Kiểm tra tính hợp lệ cấu hình đầu nối đích theo `config_model`."""
        _, result = validate_pydantic_config(self.config_model, config)
        return result

    @abstractmethod
    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra kết nối và quyền ghi tới hệ thống đích."""

    @abstractmethod
    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        """Ghi danh sách `IntegrationRecord` tới hệ thống đích."""

    @abstractmethod
    def capabilities(self) -> set[ConnectorCapability]:
        """Khai báo tập `ConnectorCapability` mà đầu nối đích thực sự hỗ trợ."""


@dataclass(frozen=True)
class PluginPackage:
    """Đơn vị đóng gói chuẩn trả về bởi hàm entry point của mỗi Plugin UIP.

    Mục đích:
        Gom `PluginManifest` và các factory khởi tạo `SourceConnector` / `SinkConnector`
        tại chỗ để `PluginDiscovery` và `PluginRegistry` nạp an toàn mà không chạm `uip-core`.
    """

    manifest: PluginManifest
    source_factories: Mapping[str, Callable[[], SourceConnector]] = field(default_factory=dict)
    sink_factories: Mapping[str, Callable[[], SinkConnector]] = field(default_factory=dict)

    def create_source(self, connector_id: str) -> SourceConnector:
        """Khởi tạo thực thể `SourceConnector` theo `connector_id`."""
        if connector_id not in self.source_factories:
            raise ConnectorConfigError(
                message=(
                    f"Plugin '{self.manifest.plugin_id}' không cung cấp đầu nối nguồn "
                    f"'{connector_id}'."
                ),
                error_code="CONNECTOR_FACTORY_NOT_FOUND",
                details={"plugin_id": self.manifest.plugin_id, "connector_id": connector_id},
            )
        return self.source_factories[connector_id]()

    def create_sink(self, connector_id: str) -> SinkConnector:
        """Khởi tạo thực thể `SinkConnector` theo `connector_id`."""
        if connector_id not in self.sink_factories:
            raise ConnectorConfigError(
                message=(
                    f"Plugin '{self.manifest.plugin_id}' không cung cấp đầu nối đích "
                    f"'{connector_id}'."
                ),
                error_code="CONNECTOR_FACTORY_NOT_FOUND",
                details={"plugin_id": self.manifest.plugin_id, "connector_id": connector_id},
            )
        return self.sink_factories[connector_id]()

    def missing_connector_factories(self) -> list[str]:
        """Liệt kê các `connector_id` đã khai báo trong manifest nhưng thiếu factory."""
        missing: list[str] = []
        for spec in self.manifest.connector_definitions:
            if spec.direction == ConnectorDirection.SOURCE:
                if spec.connector_id not in self.source_factories:
                    missing.append(spec.connector_id)
            elif spec.connector_id not in self.sink_factories:
                missing.append(spec.connector_id)
        return missing
