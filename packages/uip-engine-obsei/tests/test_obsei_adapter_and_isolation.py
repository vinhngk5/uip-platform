"""Kiểm thử tích hợp `ObseiEngineAdapter`, DuckDB single-writer và PII redaction."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from obsei.store import httpfs_installed
from uip_core import (
    ConnectorDirection,
    ConnectorInstance,
    EngineAdapter,
    EngineExecutionError,
    JobState,
    PipelineDefinition,
    RuntimeContext,
    SecretResolutionError,
    SinkConnector,
    SourceConnector,
)
from uip_engine_obsei import ObseiEngineAdapter
from uip_plugin_builtin_core.connectors import CsvSourceConnector, JsonlSinkConnector


class _DictSecretProvider:
    """SecretProvider giả lập chỉ dùng cho test `ObseiEngineAdapter`."""

    @property
    def provider_name(self) -> str:
        return "test_dict"

    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    def resolve(self, secret_key: str, *, tenant_id: str, version: str = "latest") -> str:
        full_key = f"{tenant_id}:{secret_key}"
        if full_key in self._values:
            return self._values[full_key]
        raise SecretResolutionError(message=f"Không tìm thấy bí mật '{secret_key}'.")

    def exists(self, secret_key: str, *, tenant_id: str) -> bool:
        return f"{tenant_id}:{secret_key}" in self._values


def _build_csv_to_jsonl_pipeline(
    *,
    tenant_id: str,
    src_dir: Path,
    out_dir: Path,
) -> tuple[PipelineDefinition, dict[str, SourceConnector | SinkConnector]]:
    src_inst = ConnectorInstance(
        tenant_id=tenant_id,
        workspace_id="wsp_1",
        connector_definition_id="csv-source",
        name="csv_in",
        direction=ConnectorDirection.SOURCE,
        config={"base_dir": str(src_dir), "file_path": "feedback.csv", "id_column": "id"},
    )
    dst_inst = ConnectorInstance(
        tenant_id=tenant_id,
        workspace_id="wsp_1",
        connector_definition_id="jsonl-sink",
        name="jsonl_out",
        direction=ConnectorDirection.SINK,
        config={"base_dir": str(out_dir), "file_path": "delivered.jsonl"},
    )
    pipeline = PipelineDefinition(
        tenant_id=tenant_id,
        workspace_id="wsp_1",
        name="Obsei_CSV_To_JSONL",
        target_engine="obsei",
        inputs=[src_inst],
        outputs=[dst_inst],
    )
    instances: dict[str, SourceConnector | SinkConnector] = {
        src_inst.id: CsvSourceConnector(),
        dst_inst.id: JsonlSinkConnector(),
    }
    return pipeline, instances


def test_obsei_adapter_protocol_deploy_and_missing_db_key(tmp_path: Path) -> None:
    """Kiểm chứng `ObseiEngineAdapter`, deploy không lộ secret và bắt buộc có khóa DB."""
    adapter = ObseiEngineAdapter()
    assert isinstance(adapter, EngineAdapter)
    assert adapter.health_check().healthy is True

    pipeline, instances = _build_csv_to_jsonl_pipeline(
        tenant_id="tnt_a",
        src_dir=tmp_path,
        out_dir=tmp_path,
    )
    assert adapter.validate_definition(pipeline).is_valid is True

    ctx = RuntimeContext(
        runtime_id="rtm_01",
        tenant_id="tnt_a",
        workspace_id="wsp_1",
        execution_dir=str(tmp_path / "rt_01"),
        environment={},
    )
    dep = adapter.deploy(pipeline, ctx)
    assert dep.deployed is True
    assert dep.artifact_ref is not None
    yaml_text = Path(dep.artifact_ref).read_text(encoding="utf-8")
    parsed_yaml = yaml.safe_load(yaml_text)
    assert parsed_yaml["version"] == 1
    assert "OBSEI_DB_KEY" not in yaml_text

    # Khi allow_unencrypted_store=False và thiếu OBSEI_DB_KEY phải ném SecretResolutionError
    adapter_exec = ObseiEngineAdapter(connector_resolver=lambda inst: instances[inst.id])
    with pytest.raises(SecretResolutionError) as exc_info:
        adapter_exec.submit_execution("job_no_key", pipeline, ctx)
    assert exc_info.value.error_code == "SECRET_RESOLUTION_FAILED"


def test_obsei_adapter_encryption_unavailable_or_encrypted_execution(tmp_path: Path) -> None:
    """Kiểm tra thực thi với Encrypted DuckDB nếu có httpfs, hoặc báo lỗi minh bạch nếu thiếu."""
    src_dir = tmp_path / "src"
    out_dir = tmp_path / "out"
    src_dir.mkdir()
    (src_dir / "feedback.csv").write_text(
        "id,text,rating\n1,Liên hệ user@example.com để hỗ trợ,5\n",
        encoding="utf-8",
    )
    pipeline, instances = _build_csv_to_jsonl_pipeline(
        tenant_id="tnt_enc",
        src_dir=src_dir,
        out_dir=out_dir,
    )
    secret_provider = _DictSecretProvider(
        {"tnt_enc:db_key_secret": "super-secret-obsei-db-key-32-chars"}
    )
    adapter = ObseiEngineAdapter(
        connector_resolver=lambda inst: instances[inst.id],
        secret_provider=secret_provider,
        allow_unencrypted_store=False,
    )
    ctx = RuntimeContext(
        runtime_id="rtm_enc",
        tenant_id="tnt_enc",
        workspace_id="wsp_1",
        execution_dir=str(tmp_path / "rt_enc"),
        environment={
            "UIP_OBSEI_DB_KEY_SECRET": "db_key_secret",
            "OBSEI_EGRESS_MODE": "air_gapped",
        },
    )

    if httpfs_installed():
        status = adapter.submit_execution("job_enc_1", pipeline, ctx)
        assert status.state == JobState.SUCCEEDED
        assert status.records_read == 1
        assert status.records_written == 1
        assert (Path(ctx.execution_dir) / "obsei.duckdb").is_file()
    else:
        with pytest.raises(EngineExecutionError) as exc_info:
            adapter.submit_execution("job_enc_1", pipeline, ctx)
        assert exc_info.value.error_code == "OBSEI_ENCRYPTION_UNAVAILABLE"


def test_obsei_adapter_isolated_single_writer_two_runtimes_and_pii_redaction(
    tmp_path: Path,
) -> None:
    """Chạy 2 runtime độc lập trên 2 `execution_dir` với Obsei PII redaction thực tế."""
    use_unencrypted = not httpfs_installed()

    for idx in (1, 2):
        src_dir = tmp_path / f"src_{idx}"
        out_dir = tmp_path / f"out_{idx}"
        rt_dir = tmp_path / f"rt_{idx}"
        src_dir.mkdir()
        (src_dir / "feedback.csv").write_text(
            f"id,text,rating\n{idx},Email của tôi là alice{idx}@example.com,5\n",
            encoding="utf-8",
        )
        pipeline, instances = _build_csv_to_jsonl_pipeline(
            tenant_id=f"tnt_{idx}",
            src_dir=src_dir,
            out_dir=out_dir,
        )

        def _resolve(
            inst: ConnectorInstance,
            mapping: dict[str, SourceConnector | SinkConnector] = instances,
        ) -> SourceConnector | SinkConnector:
            return mapping[inst.id]

        adapter = ObseiEngineAdapter(
            connector_resolver=_resolve,
            allow_unencrypted_store=use_unencrypted,
        )
        ctx = RuntimeContext(
            runtime_id=f"rtm_{idx}",
            tenant_id=f"tnt_{idx}",
            workspace_id="wsp_1",
            execution_dir=str(rt_dir),
            environment={
                "OBSEI_DB_KEY": f"tenant-{idx}-unique-encryption-key-2026",
                "OBSEI_PSEUDONYM_SALT": f"tenant-{idx}-unique-salt-16-bytes",
                "OBSEI_EGRESS_MODE": "air_gapped",
            },
        )
        status = adapter.submit_execution(f"job_rt_{idx}", pipeline, ctx)
        assert status.state == JobState.SUCCEEDED
        assert status.records_read == 1
        assert status.records_written == 1
        assert (rt_dir / "obsei.duckdb").is_file()
        assert adapter.get_execution_status(f"job_rt_{idx}").state == JobState.SUCCEEDED

        delivered_lines = (out_dir / "delivered.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(delivered_lines) == 1
        delivered_record = json.loads(delivered_lines[0])
        assert f"alice{idx}@example.com" not in delivered_record["payload"]["text"]
