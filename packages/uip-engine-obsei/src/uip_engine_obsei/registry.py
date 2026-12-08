"""Engine Registry và Ma trận Tương thích (Compatibility Matrix) cho đa Execution Engine."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from uip_core import (
    CompatibilityCheckResult,
    ConnectorCapability,
    ConnectorDefinition,
    EngineAdapter,
    EngineExecutionError,
    EngineHealthStatus,
    ExecutionEngine,
    PipelineDefinition,
    negotiate_engine_compatibility,
    require_engine_compatibility,
)


@dataclass(frozen=True)
class RegisteredEngine:
    """Thông tin đăng ký gồm `ExecutionEngine` metadata và thể hiện `EngineAdapter`."""

    metadata: ExecutionEngine
    adapter: EngineAdapter


class EngineRegistry:
    """Bộ quản lý đăng ký các `EngineAdapter` (`obsei`, `mock`, engine tương lai)."""

    def __init__(self) -> None:
        self._engines: dict[str, RegisteredEngine] = {}

    def register(
        self,
        adapter: EngineAdapter,
        *,
        name: str,
        version: str,
        supported_connector_capabilities: set[ConnectorCapability] | None = None,
        is_active: bool = True,
        replace: bool = False,
    ) -> ExecutionEngine:
        """Đăng ký một `EngineAdapter` mới vào hệ thống.

        Tham số:
            adapter: Đối tượng triển khai hợp đồng `EngineAdapter` của `uip-core`.
            name: Tên hiển thị của engine.
            version: Phiên bản engine thực tế.
            supported_connector_capabilities: Tập năng lực đầu nối tương thích với engine.
            is_active: Trạng thái sẵn sàng sử dụng.
            replace: Cho phép ghi đè nếu đã tồn tại `engine_type`.

        Giá trị trả về:
            Thực thể `ExecutionEngine` đã đăng ký.

        Ngoại lệ:
            EngineExecutionError: Khi `engine_type` bị trùng và `replace=False`.
        """
        engine_type = adapter.engine_type
        if engine_type in self._engines and not replace:
            raise EngineExecutionError(
                message=f"Execution Engine '{engine_type}' đã được đăng ký trước đó.",
                error_code="ENGINE_ALREADY_REGISTERED",
                details={"engine_type": engine_type},
            )
        metadata = ExecutionEngine(
            engine_type=engine_type,
            name=name,
            version=version,
            capabilities=adapter.capabilities(),
            supported_connector_capabilities=(
                supported_connector_capabilities or set(ConnectorCapability)
            ),
            is_active=is_active,
        )
        self._engines[engine_type] = RegisteredEngine(metadata=metadata, adapter=adapter)
        return metadata

    def get(self, engine_type: str) -> RegisteredEngine:
        """Truy xuất engine đã đăng ký theo `engine_type`."""
        if engine_type not in self._engines:
            raise EngineExecutionError(
                message=f"Không tìm thấy Execution Engine '{engine_type}' trong Registry.",
                error_code="ENGINE_NOT_FOUND",
                details={"engine_type": engine_type},
            )
        return self._engines[engine_type]

    def list_engines(self, *, active_only: bool = True) -> list[ExecutionEngine]:
        """Liệt kê danh sách `ExecutionEngine` đã đăng ký."""
        items = [entry.metadata for entry in self._engines.values()]
        if active_only:
            return [item for item in items if item.is_active]
        return items

    def health_report(self) -> dict[str, EngineHealthStatus]:
        """Kiểm tra trạng thái sức khỏe của toàn bộ engine đã đăng ký."""
        return {
            engine_type: entry.adapter.health_check()
            for engine_type, entry in self._engines.items()
        }


class CompatibilityMatrix:
    """Ma trận đối chiếu năng lực giữa `PipelineDefinition`, đầu nối và `EngineRegistry`."""

    def __init__(self, registry: EngineRegistry) -> None:
        self._registry = registry

    def evaluate(
        self,
        pipeline: PipelineDefinition,
        connector_definitions: Sequence[ConnectorDefinition] = (),
        required_connector_capabilities: dict[str, set[ConnectorCapability]] | None = None,
    ) -> CompatibilityCheckResult:
        """Kiểm tra tương thích cho `pipeline.target_engine` mà không ném ngoại lệ."""
        registered = self._registry.get(pipeline.target_engine)
        return negotiate_engine_compatibility(
            pipeline=pipeline,
            engine=registered.metadata,
            connector_definitions=connector_definitions,
            required_connector_capabilities=required_connector_capabilities,
        )

    def ensure_compatible(
        self,
        pipeline: PipelineDefinition,
        connector_definitions: Sequence[ConnectorDefinition] = (),
        required_connector_capabilities: dict[str, set[ConnectorCapability]] | None = None,
    ) -> EngineAdapter:
        """Xác thực tương thích và trả về `EngineAdapter` sẵn sàng thực thi.

        Ngoại lệ:
            EngineCapabilityMismatchError: Khi engine hoặc đầu nối không đáp ứng yêu cầu.
        """
        registered = self._registry.get(pipeline.target_engine)
        require_engine_compatibility(
            pipeline=pipeline,
            engine=registered.metadata,
            connector_definitions=connector_definitions,
            required_connector_capabilities=required_connector_capabilities,
        )
        return registered.adapter

    def matrix_summary(
        self,
        pipeline: PipelineDefinition,
        connector_definitions: Sequence[ConnectorDefinition] = (),
    ) -> dict[str, CompatibilityCheckResult]:
        """Đánh giá mức độ tương thích của `pipeline` trên toàn bộ engine trong Registry."""
        return {
            engine.engine_type: negotiate_engine_compatibility(
                pipeline=pipeline,
                engine=engine,
                connector_definitions=connector_definitions,
            )
            for engine in self._registry.list_engines(active_only=False)
        }
