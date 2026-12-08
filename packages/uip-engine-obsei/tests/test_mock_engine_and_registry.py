"""Kiểm thử `EngineRegistry`, `CompatibilityMatrix` và thay thế bằng `MockEngineAdapter`."""

from __future__ import annotations

from pathlib import Path

import pytest
from obsei.store import httpfs_installed
from uip_core import (
    ConnectorCapability,
    ConnectorDefinition,
    ConnectorDirection,
    ConnectorInstance,
    EngineCapability,
    EngineCapabilityMismatchError,
    JobState,
    PipelineDefinition,
    RuntimeContext,
    SinkConnector,
    SourceConnector,
)
from uip_engine_obsei import (
    CompatibilityMatrix,
    EngineRegistry,
    FieldMappingTransform,
    MetadataEnrichmentTransform,
    MockEngineAdapter,
    ObseiEngineAdapter,
)
from uip_plugin_builtin_core.connectors import CsvSourceConnector, JsonlSinkConnector


def test_engine_registry_and_compatibility_matrix() -> None:
    """Kiểm tra đăng ký nhiều engine và từ chối khi thiếu năng lực."""
    registry = EngineRegistry()
    obsei_adapter = ObseiEngineAdapter()
    mock_adapter = MockEngineAdapter()

    registry.register(obsei_adapter, name="Obsei 1.x", version="1.1.1")
    registry.register(mock_adapter, name="Mock Engine", version="0.1.0")

    engines = registry.list_engines()
    assert {e.engine_type for e in engines} == {"obsei", "mock"}
    health = registry.health_report()
    assert health["obsei"].healthy is True
    assert health["mock"].healthy is True

    matrix = CompatibilityMatrix(registry)
    conn_def = ConnectorDefinition(
        plugin_version_id="plv_1",
        connector_id="csv-source",
        name="CSV",
        version="0.1.0",
        direction=ConnectorDirection.SOURCE,
        capabilities={ConnectorCapability.BATCH_READ, ConnectorCapability.PAGINATION},
        supported_engines=["obsei", "mock"],
    )
    src_inst = ConnectorInstance(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connector_definition_id=conn_def.id,
        name="csv_in",
        direction=ConnectorDirection.SOURCE,
    )

    # Pipeline đòi PII_REDACTION: chạy được trên 'obsei', bị từ chối trên 'mock' mặc định
    pipe_obsei = PipelineDefinition(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        name="PII Pipeline",
        target_engine="obsei",
        inputs=[src_inst],
        engine_requirements={EngineCapability.PII_REDACTION},
    )
    selected = matrix.ensure_compatible(pipe_obsei, connector_definitions=[conn_def])
    assert selected.engine_type == "obsei"

    pipe_mock_fail = pipe_obsei.model_copy(update={"target_engine": "mock"})
    with pytest.raises(EngineCapabilityMismatchError) as exc_info:
        matrix.ensure_compatible(pipe_mock_fail, connector_definitions=[conn_def])
    assert exc_info.value.error_code == "ENGINE_CAPABILITY_MISMATCH"

    summary = matrix.matrix_summary(pipe_obsei, connector_definitions=[conn_def])
    assert summary["obsei"].compatible is True
    assert summary["mock"].compatible is False


def test_swap_obsei_and_mock_engine_without_touching_core_or_connectors(tmp_path: Path) -> None:
    """Chứng minh cùng một Pipeline & Builtin Connectors chạy được trên cả Obsei và Mock Engine."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "data.csv").write_text("id,text,rating\n1,Sản phẩm ổn,4\n", encoding="utf-8")

    out_obsei = tmp_path / "out_obsei"
    out_mock = tmp_path / "out_mock"

    src_inst = ConnectorInstance(
        tenant_id="tnt_swap",
        workspace_id="wsp_swap",
        connector_definition_id="csv-source",
        name="csv_source",
        direction=ConnectorDirection.SOURCE,
        config={"base_dir": str(src_dir), "file_path": "data.csv", "id_column": "id"},
    )
    dst_obsei = ConnectorInstance(
        tenant_id="tnt_swap",
        workspace_id="wsp_swap",
        connector_definition_id="jsonl-sink",
        name="jsonl_sink",
        direction=ConnectorDirection.SINK,
        config={"base_dir": str(out_obsei), "file_path": "out.jsonl"},
    )
    dst_mock = dst_obsei.model_copy(
        update={"config": {"base_dir": str(out_mock), "file_path": "out.jsonl"}}
    )

    connector_map: dict[str, SourceConnector | SinkConnector] = {
        src_inst.id: CsvSourceConnector(),
        dst_obsei.id: JsonlSinkConnector(),
    }

    obsei_pipe = PipelineDefinition(
        tenant_id="tnt_swap",
        workspace_id="wsp_swap",
        name="Swap_Pipeline",
        target_engine="obsei",
        inputs=[src_inst],
        outputs=[dst_obsei],
    )
    mock_pipe = obsei_pipe.model_copy(update={"target_engine": "mock", "outputs": [dst_mock]})

    obsei_adapter = ObseiEngineAdapter(
        connector_resolver=lambda inst: connector_map[inst.id],
        allow_unencrypted_store=not httpfs_installed(),
    )
    mock_adapter = MockEngineAdapter(
        connector_resolver=lambda inst: connector_map[inst.id],
        transforms=[
            FieldMappingTransform({"rating": "score"}),
            MetadataEnrichmentTransform({"engine": "mock"}),
        ],
    )

    obsei_status = obsei_adapter.submit_execution(
        "job_swap_obsei",
        obsei_pipe,
        RuntimeContext(
            runtime_id="rt_obsei",
            tenant_id="tnt_swap",
            workspace_id="wsp_swap",
            execution_dir=str(tmp_path / "rt_obsei"),
            environment={"OBSEI_DB_KEY": "swap-test-db-key-at-least-16"},
        ),
    )
    mock_status = mock_adapter.submit_execution(
        "job_swap_mock",
        mock_pipe,
        RuntimeContext(
            runtime_id="rt_mock",
            tenant_id="tnt_swap",
            workspace_id="wsp_swap",
            execution_dir=str(tmp_path / "rt_mock"),
        ),
    )

    assert obsei_status.state == JobState.SUCCEEDED
    assert obsei_status.records_written == 1
    assert mock_status.state == JobState.SUCCEEDED
    assert mock_status.records_written == 1
    assert (out_obsei / "out.jsonl").is_file()
    assert (out_mock / "out.jsonl").is_file()
