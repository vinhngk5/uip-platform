"""Kiểm thử ánh xạ hai chiều `IntegrationRecord <-> Obsei Record`, `ObseiConfig` & Transforms."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from obsei.core.record import Enrichment
from uip_core import (
    ConnectorDirection,
    ConnectorInstance,
    IntegrationRecord,
    PipelineDefinition,
    Router,
    TransformationStep,
)
from uip_engine_obsei import (
    ConditionalMultiSinkRouter,
    FieldMappingTransform,
    FilterTransform,
    MetadataEnrichmentTransform,
    RoutingConditionRule,
    compile_obsei_config,
    integration_record_to_obsei_record,
    obsei_record_to_integration_record,
)


def _sample_record() -> IntegrationRecord:
    return IntegrationRecord(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connection_id="cnn_1",
        source_id="cin_src_1",
        external_id="fb-001",
        event_type="feedback.created",
        event_time=datetime(2026, 12, 8, 9, 0, 0, tzinfo=UTC),
        payload={
            "text": "Ứng dụng chạy mượt nhưng giao diện cần rõ hơn",
            "author": "nguyenvana@example.com",
            "rating": 4,
            "lang": "vi",
            "channel": "mobile",
        },
        metadata={"region": "vn"},
        trace_id="trace-123",
    )


def test_bidirectional_record_mapping_preserves_original_data_and_enrichments() -> None:
    """Đảm bảo ánh xạ hai chiều không làm mất dữ liệu gốc và giữ pseudonym/enrichments."""
    rec = _sample_record()
    salt = b"0123456789abcdef0123456789abcdef"

    obsei_rec = integration_record_to_obsei_record(
        rec,
        source_type="csv-source",
        pseudonym_salt=salt,
    )
    assert obsei_rec.source.type == "csv-source"
    assert obsei_rec.source.native_id == "fb-001"
    assert obsei_rec.author is not None
    assert obsei_rec.author.pseudonym.startswith("psn_")

    enriched = obsei_rec.with_enrichment(
        "classify",
        Enrichment(value={"sentiment": "positive"}, confidence=0.92, model="test"),
    )
    restored = obsei_record_to_integration_record(
        enriched,
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connection_id="cnn_1",
    )
    assert restored.id == rec.id
    assert restored.payload["channel"] == "mobile"
    assert restored.payload["rating"] == 4
    assert restored.trace_id == "trace-123"
    assert restored.metadata["region"] == "vn"
    assert "obsei_author_pseudonym" in restored.metadata
    assert "obsei_enrichments" in restored.metadata


def test_compile_obsei_config_produces_valid_obsei_yaml_model(tmp_path: Path) -> None:
    """Kiểm chứng `compile_obsei_config` sinh đúng schema `obsei.config.ObseiConfig`."""
    src = ConnectorInstance(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connector_definition_id="cdf_csv",
        name="Nguon CSV",
        direction=ConnectorDirection.SOURCE,
    )
    dst = ConnectorInstance(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connector_definition_id="cdf_jsonl",
        name="Dich JSONL",
        direction=ConnectorDirection.SINK,
    )
    pipeline = PipelineDefinition(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        name="Pipeline Phan Hoi",
        inputs=[src],
        outputs=[dst],
    )

    compiled = compile_obsei_config(
        pipeline,
        runtime_dir=tmp_path / "rt_01",
        egress_mode="air_gapped",
    )
    assert compiled.version == 1
    assert compiled.store.path == tmp_path / "rt_01" / "obsei.duckdb"
    assert compiled.store.unencrypted is False
    assert compiled.egress is not None
    assert compiled.egress.mode == "air_gapped"
    assert compiled.pipelines[0].sources[0].type == "uip_source_bridge"


def test_transformations_and_conditional_multi_sink_router() -> None:
    """Kiểm thử `TransformationStep` và `Router` hoạt động độc lập với Engine."""
    rec_high = _sample_record()
    rec_low = _sample_record().model_copy(
        update={"id": "rec_low", "external_id": "fb-002", "payload": {"rating": 1, "text": "Lỗi"}}
    )

    mapper = FieldMappingTransform({"channel": "source_channel"})
    filt = FilterTransform(lambda r: int(str(r.payload.get("rating", 0))) >= 2)
    enricher = MetadataEnrichmentTransform({"env": "test"})
    assert isinstance(mapper, TransformationStep)
    assert isinstance(filt, TransformationStep)
    assert isinstance(enricher, TransformationStep)

    step1 = mapper.transform([rec_high, rec_low])
    step2 = filt.transform(step1)
    step3 = enricher.transform(step2)
    assert len(step3) == 1
    assert step3[0].payload["source_channel"] == "mobile"
    assert step3[0].metadata["env"] == "test"

    router = ConditionalMultiSinkRouter(
        rules=[
            RoutingConditionRule(
                field_path="payload.rating",
                expected_value=4,
                target_sink_ids=("sink_priority", "sink_archive"),
            )
        ],
        default_sinks=("sink_archive",),
    )
    assert isinstance(router, Router)
    assert router.route(rec_high, ["sink_priority", "sink_archive"]) == [
        "sink_priority",
        "sink_archive",
    ]
    assert router.route(rec_low, ["sink_priority", "sink_archive"]) == ["sink_archive"]
