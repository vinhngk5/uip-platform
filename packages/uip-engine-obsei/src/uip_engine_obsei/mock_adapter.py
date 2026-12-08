"""Triển khai `MockEngineAdapter` phục vụ kiểm thử xác định và chứng minh đa Engine."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel
from uip_core import (
    ConnectorInstance,
    EngineCapability,
    EngineDeploymentResult,
    EngineExecutionError,
    EngineExecutionStatus,
    EngineHealthStatus,
    IntegrationRecord,
    JobState,
    PipelineDefinition,
    Router,
    RuntimeContext,
    SinkConnector,
    SourceConnector,
    TransformationStep,
    ValidationResult,
)

ConnectorResolver = Callable[[ConnectorInstance], SourceConnector | SinkConnector]

_DEFAULT_MOCK_CAPABILITIES: frozenset[EngineCapability] = frozenset(
    {
        EngineCapability.BATCH_PROCESSING,
        EngineCapability.CONDITIONAL_ROUTING,
        EngineCapability.INCREMENTAL_CURSOR,
        EngineCapability.EPHEMERAL_DIAGNOSTICS,
    }
)


class MockEngineAdapter:
    """Engine giả lập tuân thủ đầy đủ `EngineAdapter` contract của `uip-core`.

    Mục đích:
        Cho phép kiểm thử toàn bộ luồng Pipeline (`Source -> Transform -> Router -> Sink`)
        hoặc mô phỏng lỗi thực thi/khác biệt năng lực trong CI mà không phụ thuộc Obsei/DuckDB.
    """

    def __init__(
        self,
        *,
        engine_type: str = "mock",
        capabilities: set[EngineCapability] | None = None,
        connector_resolver: ConnectorResolver | None = None,
        transforms: Sequence[TransformationStep] = (),
        router: Router | None = None,
        simulate_failure_message: str | None = None,
    ) -> None:
        self._engine_type = engine_type
        self._capabilities = (
            set(capabilities) if capabilities is not None else set(_DEFAULT_MOCK_CAPABILITIES)
        )
        self._connector_resolver = connector_resolver
        self._transforms = list(transforms)
        self._router = router
        self._simulate_failure_message = simulate_failure_message
        self._executions: dict[str, EngineExecutionStatus] = {}

    @property
    def engine_type(self) -> str:
        """Tên định danh của mock engine."""
        return self._engine_type

    def capabilities(self) -> set[EngineCapability]:
        """Trả về tập năng lực cấu hình cho mock engine."""
        return set(self._capabilities)

    def _coerce_pipeline(self, pipeline: BaseModel | Mapping[str, Any]) -> PipelineDefinition:
        if isinstance(pipeline, PipelineDefinition):
            return pipeline
        if isinstance(pipeline, BaseModel):
            return PipelineDefinition.model_validate(pipeline.model_dump())
        return PipelineDefinition.model_validate(dict(pipeline))

    def validate_definition(self, pipeline: BaseModel | Mapping[str, Any]) -> ValidationResult:
        """Kiểm tra cấu trúc cơ bản của `PipelineDefinition`."""
        try:
            parsed = self._coerce_pipeline(pipeline)
        except Exception as exc:
            return ValidationResult(is_valid=False, errors=[str(exc)])

        missing = parsed.engine_requirements - self._capabilities
        if missing:
            missing_text = ", ".join(sorted(cap.value for cap in missing))
            return ValidationResult(
                is_valid=False,
                errors=[f"Engine '{self._engine_type}' thiếu năng lực yêu cầu: {missing_text}."],
            )
        return ValidationResult(is_valid=True)

    def deploy(
        self,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineDeploymentResult:
        """Giả lập bước triển khai Pipeline trên môi trường kiểm thử."""
        parsed = self._coerce_pipeline(pipeline)
        return EngineDeploymentResult(
            deployed=True,
            engine_type=self._engine_type,
            artifact_ref=f"mock://{runtime_context.runtime_id}/{parsed.id}",
            message=f"Đã triển khai giả lập pipeline '{parsed.name}'.",
        )

    def submit_execution(
        self,
        job_id: str,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineExecutionStatus:
        """Thực thi trực tiếp trong bộ nhớ hoặc mô phỏng lỗi nếu được cấu hình."""
        if self._simulate_failure_message is not None:
            failed = EngineExecutionStatus(
                execution_id=job_id,
                state=JobState.FAILED,
                error_code="MOCK_SIMULATED_FAILURE",
                message=self._simulate_failure_message,
            )
            self._executions[job_id] = failed
            return failed

        parsed = self._coerce_pipeline(pipeline)
        if self._connector_resolver is None:
            status = EngineExecutionStatus(
                execution_id=job_id,
                state=JobState.SUCCEEDED,
                records_read=0,
                records_written=0,
                message=f"Đã chạy giả lập thành công pipeline '{parsed.name}'.",
            )
            self._executions[job_id] = status
            return status

        collected: list[IntegrationRecord] = []
        for src_inst in parsed.inputs:
            connector = self._connector_resolver(src_inst)
            if not isinstance(connector, SourceConnector):
                raise EngineExecutionError(
                    message=f"Đầu nối '{src_inst.name}' không phải SourceConnector.",
                    error_code="INVALID_SOURCE_CONNECTOR",
                )
            batch = connector.read(dict(src_inst.config))
            collected.extend(batch.records)

        records = list(collected)
        for step in self._transforms:
            records = step.transform(records)

        written_total = 0
        if parsed.outputs:
            sink_ids = [out.id for out in parsed.outputs]
            sink_buckets: dict[str, list[IntegrationRecord]] = {sid: [] for sid in sink_ids}
            for rec in records:
                targets = (
                    self._router.route(rec, sink_ids) if self._router is not None else sink_ids
                )
                for target_id in targets:
                    if target_id in sink_buckets:
                        sink_buckets[target_id].append(rec)

            for dst_inst in parsed.outputs:
                bucket = sink_buckets.get(dst_inst.id, [])
                if not bucket:
                    continue
                sink_conn = self._connector_resolver(dst_inst)
                if not isinstance(sink_conn, SinkConnector):
                    raise EngineExecutionError(
                        message=f"Đầu nối '{dst_inst.name}' không phải SinkConnector.",
                        error_code="INVALID_SINK_CONNECTOR",
                    )
                res = sink_conn.write(
                    dict(dst_inst.config),
                    bucket,
                    idempotency_key=f"{job_id}:{dst_inst.id}",
                )
                written_total += res.written_count

        status = EngineExecutionStatus(
            execution_id=job_id,
            state=JobState.SUCCEEDED,
            records_read=len(collected),
            records_written=written_total,
            message=f"MockEngineAdapter đã hoàn tất pipeline '{parsed.name}'.",
        )
        self._executions[job_id] = status
        return status

    def get_execution_status(self, execution_id: str) -> EngineExecutionStatus:
        """Lấy trạng thái lượt thực thi theo `execution_id`."""
        if execution_id not in self._executions:
            raise EngineExecutionError(
                message=f"Không tìm thấy lượt thực thi giả lập '{execution_id}'.",
                error_code="EXECUTION_NOT_FOUND",
            )
        return self._executions[execution_id]

    def cancel_execution(self, execution_id: str) -> EngineExecutionStatus:
        """Hủy lượt thực thi giả lập."""
        current = self.get_execution_status(execution_id)
        cancelled = current.model_copy(
            update={"state": JobState.CANCELLED, "message": "Đã hủy lượt thực thi giả lập."}
        )
        self._executions[execution_id] = cancelled
        return cancelled

    def health_check(self) -> EngineHealthStatus:
        """Kiểm tra trạng thái sức khỏe của Mock Engine."""
        return EngineHealthStatus(
            healthy=True,
            engine_type=self._engine_type,
            version="0.1.0",
            message="MockEngineAdapter luôn sẵn sàng cho kiểm thử.",
        )
