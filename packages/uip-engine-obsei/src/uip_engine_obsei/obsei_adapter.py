"""Triển khai `ObseiEngineAdapter` tích hợp Obsei 1.x với Encrypted DuckDB cô lập."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

import yaml
from obsei._version import __version__ as _OBSEI_VERSION
from obsei.llm.egress import EgressPolicy
from obsei.pipeline import Pipeline as ObseiPipeline
from obsei.pipeline import SourceSpec as ObseiSourceSpec
from obsei.pipeline import run as run_obsei_pipeline
from obsei.privacy.names import NamesConfig, redactor_for
from obsei.privacy.redact import ALL_REGIONS
from obsei.store import EncryptionUnavailableError, Store, StoreError
from obsei.store.duckdb_store import DB_KEY_ENV_VAR, EXTENSIONS_ENV_VAR, MIN_KEY_LENGTH
from pydantic import BaseModel
from uip_core import (
    ConnectorInstance,
    EngineCapability,
    EngineDeploymentResult,
    EngineExecutionError,
    EngineExecutionStatus,
    EngineHealthStatus,
    JobState,
    PipelineDefinition,
    RuntimeContext,
    SecretProvider,
    SecretResolutionError,
    SinkConnector,
    SourceConnector,
    ValidationResult,
)

from uip_engine_obsei.bridge import UipSinkToObseiBridge, UipSourceToObseiBridge
from uip_engine_obsei.mappers import EgressModeLiteral, compile_obsei_config

ConnectorResolver = Callable[[ConnectorInstance], SourceConnector | SinkConnector]

_DEFAULT_SALT_ENV_VAR = "OBSEI_PSEUDONYM_SALT"
_DEFAULT_EGRESS_ENV_VAR = "OBSEI_EGRESS_MODE"
_MIN_SALT_BYTES = 16


class ObseiEngineAdapter:
    """Bộ chuyển đổi thực thi Pipeline UIP thông qua `obsei >= 1.1.0, < 2.0.0`.

    Mục đích:
        Biên dịch `PipelineDefinition` thành `obsei.yaml` hợp lệ, bọc các UIP connectors
        qua giao thức `Source`/`Sink` của Obsei, cấp phát thư mục dữ liệu và tệp
        Encrypted DuckDB riêng cho từng `RuntimeContext` (đảm bảo single-writer).
    """

    def __init__(
        self,
        *,
        connector_resolver: ConnectorResolver | None = None,
        secret_provider: SecretProvider | None = None,
        allow_unencrypted_store: bool = False,
        default_egress_mode: EgressModeLiteral = "air_gapped",
    ) -> None:
        self._connector_resolver = connector_resolver
        self._secret_provider = secret_provider
        self._allow_unencrypted_store = allow_unencrypted_store
        self._default_egress_mode: EgressModeLiteral = default_egress_mode
        self._executions: dict[str, EngineExecutionStatus] = {}

    @property
    def engine_type(self) -> str:
        """Tên định danh của engine Obsei."""
        return "obsei"

    def capabilities(self) -> set[EngineCapability]:
        """Tập năng lực thực sự được Obsei 1.x hỗ trợ."""
        return {
            EngineCapability.PII_REDACTION,
            EngineCapability.AUTHOR_PSEUDONYMIZATION,
            EngineCapability.CONDITIONAL_ROUTING,
            EngineCapability.INCREMENTAL_CURSOR,
            EngineCapability.LLM_ENRICHMENT,
            EngineCapability.ENCRYPTED_LOCAL_STORE,
            EngineCapability.EPHEMERAL_DIAGNOSTICS,
            EngineCapability.BATCH_PROCESSING,
        }

    def _coerce_pipeline(self, pipeline: BaseModel | Mapping[str, Any]) -> PipelineDefinition:
        if isinstance(pipeline, PipelineDefinition):
            return pipeline
        if isinstance(pipeline, BaseModel):
            return PipelineDefinition.model_validate(pipeline.model_dump())
        return PipelineDefinition.model_validate(dict(pipeline))

    def _resolve_egress_mode(self, runtime_context: RuntimeContext) -> EgressModeLiteral:
        raw_mode = runtime_context.environment.get(
            _DEFAULT_EGRESS_ENV_VAR,
            self._default_egress_mode,
        )
        if raw_mode in ("air_gapped", "private", "hybrid"):
            return cast(EgressModeLiteral, raw_mode)
        raise EngineExecutionError(
            message=f"Chế độ OBSEI_EGRESS_MODE '{raw_mode}' không hợp lệ.",
            error_code="INVALID_OBSEI_EGRESS_MODE",
            details={"egress_mode": raw_mode},
        )

    def _resolve_db_key(self, runtime_context: RuntimeContext) -> str:
        """Lấy `OBSEI_DB_KEY` từ `SecretProvider` hoặc `runtime_context.environment`."""
        key = runtime_context.environment.get(DB_KEY_ENV_VAR)
        if not key and self._secret_provider is not None:
            secret_name = runtime_context.environment.get("UIP_OBSEI_DB_KEY_SECRET")
            if secret_name:
                key = self._secret_provider.resolve(
                    secret_name,
                    tenant_id=runtime_context.tenant_id,
                )
        if not key or len(key) < MIN_KEY_LENGTH:
            raise SecretResolutionError(
                message=(
                    f"Thiếu khóa mã hóa '{DB_KEY_ENV_VAR}' (tối thiểu {MIN_KEY_LENGTH} ký tự) "
                    "để khởi tạo Encrypted DuckDB cô lập cho runtime."
                ),
                details={"runtime_id": runtime_context.runtime_id},
            )
        return key

    def _resolve_pseudonym_salt(self, runtime_context: RuntimeContext) -> bytes | None:
        raw_salt = runtime_context.environment.get(_DEFAULT_SALT_ENV_VAR)
        if not raw_salt and self._secret_provider is not None:
            secret_name = runtime_context.environment.get("UIP_OBSEI_SALT_SECRET")
            if secret_name:
                raw_salt = self._secret_provider.resolve(
                    secret_name,
                    tenant_id=runtime_context.tenant_id,
                )
        if raw_salt is None:
            return None
        salt_bytes = raw_salt.encode("utf-8")
        if len(salt_bytes) < _MIN_SALT_BYTES:
            raise SecretResolutionError(
                message=(
                    f"'{_DEFAULT_SALT_ENV_VAR}' phải có ít nhất {_MIN_SALT_BYTES} bytes "
                    "để ẩn danh hóa tác giả an toàn."
                ),
                details={"runtime_id": runtime_context.runtime_id},
            )
        return salt_bytes

    def validate_definition(self, pipeline: BaseModel | Mapping[str, Any]) -> ValidationResult:
        """Kiểm tra `PipelineDefinition` có thể biên dịch thành `ObseiConfig` hợp lệ hay không."""
        try:
            parsed = self._coerce_pipeline(pipeline)
            compile_obsei_config(
                parsed,
                runtime_dir=Path("/tmp/uip-validate"),
                egress_mode=self._default_egress_mode,
                unencrypted_store=self._allow_unencrypted_store,
            )
        except Exception as exc:
            return ValidationResult(is_valid=False, errors=[str(exc)])
        return ValidationResult(is_valid=True)

    def deploy(
        self,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineDeploymentResult:
        """Biên dịch và ghi tệp `obsei.yaml` sạch (không secret) vào thư mục cô lập của runtime."""
        parsed = self._coerce_pipeline(pipeline)
        runtime_dir = Path(runtime_context.execution_dir)
        runtime_dir.mkdir(parents=True, exist_ok=True)
        egress_mode = self._resolve_egress_mode(runtime_context)

        compiled = compile_obsei_config(
            parsed,
            runtime_dir=runtime_dir,
            egress_mode=egress_mode,
            unencrypted_store=self._allow_unencrypted_store,
        )
        config_path = runtime_dir / "obsei.yaml"
        config_path.write_text(
            yaml.safe_dump(compiled.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        return EngineDeploymentResult(
            deployed=True,
            engine_type=self.engine_type,
            artifact_ref=str(config_path),
            message="Đã biên dịch và triển khai cấu hình obsei.yaml cô lập thành công.",
        )

    def _open_isolated_store(
        self,
        duckdb_path: Path,
        runtime_context: RuntimeContext,
    ) -> Store:
        """Mở tệp DuckDB cô lập single-writer với `OBSEI_DB_KEY` hoặc chế độ unencrypted."""
        ext_dir = runtime_context.environment.get(EXTENSIONS_ENV_VAR)
        previous_ext = os.environ.get(EXTENSIONS_ENV_VAR)
        if ext_dir is not None:
            os.environ[EXTENSIONS_ENV_VAR] = ext_dir

        try:
            if self._allow_unencrypted_store:
                return Store(
                    duckdb_path,
                    encryption_key=None,
                    allow_unencrypted=True,
                    install_extensions=False,
                )

            db_key = self._resolve_db_key(runtime_context)
            try:
                return Store(
                    duckdb_path,
                    encryption_key=db_key,
                    allow_unencrypted=False,
                    install_extensions=False,
                )
            except EncryptionUnavailableError as exc:
                raise EngineExecutionError(
                    message=(
                        "Không thể mở kho Encrypted DuckDB do thiếu extension 'httpfs' trong "
                        "môi trường offline. Cần cài sẵn httpfs vào OBSEI_DUCKDB_EXTENSIONS "
                        "hoặc dùng image uip-obsei-runtime."
                    ),
                    error_code="OBSEI_ENCRYPTION_UNAVAILABLE",
                    details={"duckdb_path": str(duckdb_path), "cause": str(exc)},
                ) from None
            except StoreError as exc:
                raise EngineExecutionError(
                    message=f"Lỗi khởi tạo kho dữ liệu DuckDB của Obsei: {exc}",
                    error_code="OBSEI_STORE_ERROR",
                    details={"duckdb_path": str(duckdb_path)},
                ) from None
        finally:
            if ext_dir is not None:
                if previous_ext is None:
                    os.environ.pop(EXTENSIONS_ENV_VAR, None)
                else:
                    os.environ[EXTENSIONS_ENV_VAR] = previous_ext

    def submit_execution(
        self,
        job_id: str,
        pipeline: BaseModel | Mapping[str, Any],
        runtime_context: RuntimeContext,
    ) -> EngineExecutionStatus:
        """Khởi chạy Pipeline thông qua `obsei.pipeline.run` trên thư mục DuckDB riêng biệt."""
        if self._connector_resolver is None:
            raise EngineExecutionError(
                message="Chưa cấu hình connector_resolver cho ObseiEngineAdapter.",
                error_code="MISSING_CONNECTOR_RESOLVER",
            )

        parsed = self._coerce_pipeline(pipeline)
        runtime_dir = Path(runtime_context.execution_dir)
        runtime_dir.mkdir(parents=True, exist_ok=True)
        self.deploy(parsed, runtime_context)

        egress_mode = self._resolve_egress_mode(runtime_context)
        pseudonym_salt = self._resolve_pseudonym_salt(runtime_context)
        duckdb_path = runtime_dir / "obsei.duckdb"

        source_specs: list[ObseiSourceSpec] = []
        for idx, src_inst in enumerate(parsed.inputs, start=1):
            connector = self._connector_resolver(src_inst)
            if not isinstance(connector, SourceConnector):
                raise EngineExecutionError(
                    message=f"Đầu nối '{src_inst.name}' không phải SourceConnector hợp lệ.",
                    error_code="INVALID_SOURCE_CONNECTOR",
                )
            bridge_src = UipSourceToObseiBridge(
                connector=connector,
                instance=src_inst,
                pseudonym_salt=pseudonym_salt,
            )
            source_specs.append(ObseiSourceSpec(key=f"{src_inst.name}_{idx}", source=bridge_src))

        sinks: list[UipSinkToObseiBridge] = []
        sink_keys: list[str] = []
        for idx, dst_inst in enumerate(parsed.outputs, start=1):
            connector = self._connector_resolver(dst_inst)
            if not isinstance(connector, SinkConnector):
                raise EngineExecutionError(
                    message=f"Đầu nối '{dst_inst.name}' không phải SinkConnector hợp lệ.",
                    error_code="INVALID_SINK_CONNECTOR",
                )
            bridge_sink = UipSinkToObseiBridge(
                connector=connector,
                instance=dst_inst,
                tenant_id=parsed.tenant_id,
                workspace_id=parsed.workspace_id,
                idempotency_prefix=job_id,
            )
            sinks.append(bridge_sink)
            sink_keys.append(f"{dst_inst.name}_{idx}")

        egress_policy = EgressPolicy.model_validate(
            {"mode": egress_mode, "allowed_hosts": frozenset()}
        )
        redactor = redactor_for(ALL_REGIONS, NamesConfig(), egress_policy)
        obsei_pipe = ObseiPipeline(
            name=parsed.name,
            sources=source_specs,
            sinks=sinks,
            sink_keys=sink_keys,
            redactor=redactor,
        )

        store = self._open_isolated_store(duckdb_path, runtime_context)
        try:
            report = run_obsei_pipeline(obsei_pipe, store)
        finally:
            store.close()

        status = EngineExecutionStatus(
            execution_id=job_id,
            state=JobState.SUCCEEDED,
            records_read=report.fetched,
            records_written=sum(report.sent.values()),
            message=(
                f"Đã thực thi pipeline '{parsed.name}' qua Obsei 1.x "
                f"(đọc {report.fetched}, ghi {sum(report.sent.values())})."
            ),
        )
        self._executions[job_id] = status
        return status

    def get_execution_status(self, execution_id: str) -> EngineExecutionStatus:
        """Truy vấn trạng thái của lượt thực thi theo `execution_id`."""
        if execution_id not in self._executions:
            raise EngineExecutionError(
                message=f"Không tìm thấy lượt thực thi Obsei '{execution_id}'.",
                error_code="EXECUTION_NOT_FOUND",
                details={"execution_id": execution_id},
            )
        return self._executions[execution_id]

    def cancel_execution(self, execution_id: str) -> EngineExecutionStatus:
        """Đánh dấu hủy lượt thực thi theo `execution_id`."""
        current = self.get_execution_status(execution_id)
        if current.state in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED):
            return current
        cancelled = current.model_copy(
            update={
                "state": JobState.CANCELLED,
                "message": "Đã hủy lượt thực thi Obsei theo yêu cầu.",
            }
        )
        self._executions[execution_id] = cancelled
        return cancelled

    def health_check(self) -> EngineHealthStatus:
        """Kiểm tra tình trạng sẵn sàng của gói `obsei` đã cài đặt."""
        return EngineHealthStatus(
            healthy=True,
            engine_type=self.engine_type,
            version=str(_OBSEI_VERSION),
            message=f"ObseiEngineAdapter sẵn sàng (obsei=={_OBSEI_VERSION}).",
        )
