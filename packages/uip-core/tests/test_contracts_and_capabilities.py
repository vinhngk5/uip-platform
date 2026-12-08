"""Kiểm thử hợp đồng `Protocol`, thương lượng năng lực và ngoại lệ chuẩn hóa."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    ConnectorDefinition,
    ConnectorDirection,
    ConnectorInstance,
    CursorState,
    DeliveryResult,
    EngineAdapter,
    EngineCapability,
    EngineCapabilityMismatchError,
    EngineDeploymentResult,
    EngineExecutionStatus,
    EngineHealthStatus,
    ExecutionEngine,
    IntegrationRecord,
    JobState,
    PipelineDefinition,
    ReadBatchResult,
    Router,
    RuntimeContext,
    SecretProvider,
    SinkConnector,
    SourceConnector,
    TenantAccessDeniedError,
    TransformationStep,
    ValidationResult,
    negotiate_engine_compatibility,
    require_engine_compatibility,
)


class _DummySource:
    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        return ValidationResult(is_valid=True)

    def verify_connection(
        self, config: BaseModel | dict[str, Any], secrets: dict[str, str] | None = None
    ) -> ConnectionCheckResult:
        return ConnectionCheckResult(ok=True, message="Kết nối nguồn thành công.")

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        return ReadBatchResult(records=[], next_cursor=cursor, has_more=False)

    def capabilities(self) -> set[ConnectorCapability]:
        return {ConnectorCapability.BATCH_READ, ConnectorCapability.CONNECTION_TEST}


class _DummySink:
    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult:
        return ValidationResult(is_valid=True)

    def verify_connection(
        self, config: BaseModel | dict[str, Any], secrets: dict[str, str] | None = None
    ) -> ConnectionCheckResult:
        return ConnectionCheckResult(ok=True, message="Kết nối đích thành công.")

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        return DeliveryResult(written_count=len(records))

    def capabilities(self) -> set[ConnectorCapability]:
        return {ConnectorCapability.BATCH_WRITE, ConnectorCapability.IDEMPOTENT_DELIVERY}


class _DummyEngine:
    @property
    def engine_type(self) -> str:
        return "mock"

    def capabilities(self) -> set[EngineCapability]:
        return {EngineCapability.BATCH_PROCESSING, EngineCapability.CONDITIONAL_ROUTING}

    def validate_definition(self, pipeline: BaseModel | Mapping[str, Any]) -> ValidationResult:
        return ValidationResult(is_valid=True)

    def deploy(
        self, pipeline: BaseModel | Mapping[str, Any], runtime_context: RuntimeContext
    ) -> EngineDeploymentResult:
        return EngineDeploymentResult(
            deployed=True, engine_type="mock", message="Đã triển khai giả lập."
        )

    def submit_execution(
        self,
        job_id: str,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineExecutionStatus:
        return EngineExecutionStatus(execution_id=job_id, state=JobState.RUNNING)

    def get_execution_status(self, execution_id: str) -> EngineExecutionStatus:
        return EngineExecutionStatus(execution_id=execution_id, state=JobState.SUCCEEDED)

    def cancel_execution(self, execution_id: str) -> EngineExecutionStatus:
        return EngineExecutionStatus(execution_id=execution_id, state=JobState.CANCELLED)

    def health_check(self) -> EngineHealthStatus:
        return EngineHealthStatus(
            healthy=True,
            engine_type="mock",
            version="0.1.0",
            message="Engine giả lập sẵn sàng.",
        )


class _DummySecretProvider:
    @property
    def provider_name(self) -> str:
        return "env"

    def resolve(self, secret_key: str, *, tenant_id: str, version: str = "latest") -> str:
        return f"secret-for-{tenant_id}-{secret_key}"

    def exists(self, secret_key: str, *, tenant_id: str) -> bool:
        return True


class _DummyTransform:
    @property
    def name(self) -> str:
        return "normalize"

    def transform(self, records: Sequence[IntegrationRecord]) -> list[IntegrationRecord]:
        return list(records)


class _DummyRouter:
    def route(self, record: IntegrationRecord, available_sink_ids: Sequence[str]) -> list[str]:
        return list(available_sink_ids)


def test_all_core_protocols_runtime_checkable() -> None:
    """Đảm bảo các triển khai chuẩn đều thỏa mãn `isinstance(..., Protocol)`."""
    assert isinstance(_DummySource(), SourceConnector)
    assert isinstance(_DummySink(), SinkConnector)
    assert isinstance(_DummyEngine(), EngineAdapter)
    assert isinstance(_DummySecretProvider(), SecretProvider)
    assert isinstance(_DummyTransform(), TransformationStep)
    assert isinstance(_DummyRouter(), Router)

    rec = IntegrationRecord(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connection_id="cnn_1",
        source_id="cin_1",
        external_id="ext_1",
        event_type="sample",
        event_time=datetime.now(UTC),
        payload={"ok": True},
    )
    assert _DummyRouter().route(rec, ["sink_a"]) == ["sink_a"]


def test_capability_negotiation_success_and_mismatch() -> None:
    """Kiểm tra cơ chế thương lượng năng lực phát hiện đúng trường hợp hợp lệ và thiếu năng lực."""
    conn_def = ConnectorDefinition(
        plugin_version_id="plv_1",
        connector_id="rest-api-source",
        name="REST API",
        version="1.0.0",
        direction=ConnectorDirection.SOURCE,
        capabilities={ConnectorCapability.PAGINATION},
        supported_engines=["obsei"],
    )
    source_inst = ConnectorInstance(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connector_definition_id=conn_def.id,
        name="Nguồn REST",
        direction=ConnectorDirection.SOURCE,
    )
    pipeline = PipelineDefinition(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        name="Pipeline PII",
        target_engine="obsei",
        inputs=[source_inst],
        engine_requirements={
            EngineCapability.PII_REDACTION,
            EngineCapability.ENCRYPTED_LOCAL_STORE,
        },
    )
    obsei_engine = ExecutionEngine(
        engine_type="obsei",
        name="Obsei 1.x",
        version="1.1.1",
        capabilities={
            EngineCapability.PII_REDACTION,
            EngineCapability.ENCRYPTED_LOCAL_STORE,
            EngineCapability.BATCH_PROCESSING,
        },
    )
    ok_res = negotiate_engine_compatibility(
        pipeline,
        obsei_engine,
        connector_definitions=[conn_def],
        required_connector_capabilities={"rest-api-source": {ConnectorCapability.PAGINATION}},
    )
    assert ok_res.compatible is True

    limited_engine = ExecutionEngine(
        engine_type="mock",
        name="Mock Engine",
        version="0.1.0",
        capabilities={EngineCapability.BATCH_PROCESSING},
    )
    with pytest.raises(EngineCapabilityMismatchError) as exc_info:
        require_engine_compatibility(
            pipeline,
            limited_engine,
            connector_definitions=[conn_def],
            required_connector_capabilities={
                "rest-api-source": {ConnectorCapability.INCREMENTAL_SYNC}
            },
        )
    err = exc_info.value
    assert err.error_code == "ENGINE_CAPABILITY_MISMATCH"
    assert "thiếu các năng lực bắt buộc" in err.message


def test_exception_to_dict_contract() -> None:
    """Kiểm tra ngoại lệ trả về đúng cấu trúc `{error_code, message, details}`."""
    err = TenantAccessDeniedError(
        message="Không có quyền truy cập tài nguyên của Tenant khác.",
        details={"tenant_id": "tnt_other"},
    )
    payload = err.to_dict()
    assert payload == {
        "error_code": "TENANT_ACCESS_DENIED",
        "message": "Không có quyền truy cập tài nguyên của Tenant khác.",
        "details": {"tenant_id": "tnt_other"},
    }
