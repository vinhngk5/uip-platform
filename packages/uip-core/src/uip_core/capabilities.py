"""Cơ chế thương lượng năng lực (Capability Negotiation) & ma trận tương thích Engine."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from uip_core.entities import ConnectorDefinition, ExecutionEngine, PipelineDefinition
from uip_core.enums import ConnectorCapability, EngineCapability
from uip_core.exceptions import EngineCapabilityMismatchError


class CompatibilityCheckResult(BaseModel):
    """Kết quả đối chiếu tương thích giữa `PipelineDefinition`, đầu nối và `ExecutionEngine`."""

    model_config = ConfigDict(extra="forbid")

    compatible: bool
    missing_engine_capabilities: list[EngineCapability] = Field(default_factory=list)
    unsupported_connectors: list[str] = Field(default_factory=list)
    missing_connector_capabilities: dict[str, list[ConnectorCapability]] = Field(
        default_factory=dict
    )
    reasons: list[str] = Field(default_factory=list)


def negotiate_engine_compatibility(
    pipeline: PipelineDefinition,
    engine: ExecutionEngine,
    connector_definitions: Sequence[ConnectorDefinition] = (),
    required_connector_capabilities: dict[str, set[ConnectorCapability]] | None = None,
) -> CompatibilityCheckResult:
    """Đối chiếu yêu cầu của `PipelineDefinition` với năng lực của `ExecutionEngine`.

    Mục đích:
        Thực hiện thương lượng năng lực (Capability Negotiation) trước khi triển khai
        hoặc gửi Job chạy, phát hiện sớm trường hợp thiếu tính năng engine hoặc đầu nối
        không hỗ trợ engine đã chọn.

    Tham số:
        pipeline: Định nghĩa pipeline cần kiểm tra tương thích.
        engine: Thông tin `ExecutionEngine` dự kiến sử dụng.
        connector_definitions: Danh sách `ConnectorDefinition` của các đầu vào/ra trong pipeline.
        required_connector_capabilities: Ánh xạ `connector_id` -> tập năng lực tối thiểu cần có.

    Giá trị trả về:
        Đối tượng `CompatibilityCheckResult` mô tả chi tiết trạng thái tương thích.
    """
    reasons: list[str] = []

    if not engine.is_active:
        reasons.append(f"Bộ máy thực thi '{engine.engine_type}' hiện đang bị vô hiệu hóa.")

    missing_engine_caps = sorted(
        (cap for cap in pipeline.engine_requirements if cap not in engine.capabilities),
        key=lambda item: item.value,
    )
    if missing_engine_caps:
        missing_text = ", ".join(item.value for item in missing_engine_caps)
        reasons.append(
            f"Engine '{engine.engine_type}' thiếu các năng lực bắt buộc: {missing_text}."
        )

    unsupported_connectors: list[str] = []
    missing_connector_caps: dict[str, list[ConnectorCapability]] = {}
    req_conn_map = required_connector_capabilities or {}

    for definition in connector_definitions:
        if engine.engine_type not in definition.supported_engines:
            unsupported_connectors.append(definition.connector_id)
            reasons.append(
                f"Đầu nối '{definition.connector_id}' không hỗ trợ engine '{engine.engine_type}'."
            )

        required_caps = req_conn_map.get(definition.connector_id, set())
        missing_for_conn = sorted(
            (cap for cap in required_caps if cap not in definition.capabilities),
            key=lambda item: item.value,
        )
        if missing_for_conn:
            missing_connector_caps[definition.connector_id] = missing_for_conn
            caps_text = ", ".join(item.value for item in missing_for_conn)
            reasons.append(
                f"Đầu nối '{definition.connector_id}' thiếu năng lực yêu cầu: {caps_text}."
            )

    return CompatibilityCheckResult(
        compatible=len(reasons) == 0,
        missing_engine_capabilities=missing_engine_caps,
        unsupported_connectors=unsupported_connectors,
        missing_connector_capabilities=missing_connector_caps,
        reasons=reasons,
    )


def require_engine_compatibility(
    pipeline: PipelineDefinition,
    engine: ExecutionEngine,
    connector_definitions: Sequence[ConnectorDefinition] = (),
    required_connector_capabilities: dict[str, set[ConnectorCapability]] | None = None,
) -> CompatibilityCheckResult:
    """Kiểm tra tương thích và ném `EngineCapabilityMismatchError` nếu không đạt.

    Ngoại lệ:
        EngineCapabilityMismatchError: Phát sinh khi `ExecutionEngine` hoặc đầu nối
            không đáp ứng đủ yêu cầu của Pipeline.
    """
    result = negotiate_engine_compatibility(
        pipeline=pipeline,
        engine=engine,
        connector_definitions=connector_definitions,
        required_connector_capabilities=required_connector_capabilities,
    )
    if not result.compatible:
        raise EngineCapabilityMismatchError(
            message=" ".join(result.reasons),
            details={
                "pipeline_id": pipeline.id,
                "engine_type": engine.engine_type,
                "missing_engine_capabilities": [
                    cap.value for cap in result.missing_engine_capabilities
                ],
                "unsupported_connectors": result.unsupported_connectors,
            },
        )
    return result
