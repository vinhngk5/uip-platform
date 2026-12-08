"""Trình ánh xạ hai chiều `IntegrationRecord <-> Obsei Record` và biên dịch `obsei.yaml`."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC
from pathlib import Path
from typing import Any, Literal

from obsei.config import ObseiConfig
from obsei.core.record import Author, Record, SourceRef
from obsei.privacy.pseudonym import pseudonymize
from pydantic import JsonValue
from uip_core import IntegrationRecord, PipelineDefinition

EgressModeLiteral = Literal["air_gapped", "private", "hybrid"]
_UIP_PAYLOAD_CONTEXT_KEY = "_uip_payload_json"
_UIP_META_CONTEXT_KEY = "_uip_metadata_json"
_UIP_IDS_CONTEXT_KEY = "_uip_ids_json"


def _extract_primary_text(payload: dict[str, JsonValue]) -> str:
    """Trích xuất chuỗi văn bản đại diện từ `payload` mà không làm mất phần dữ liệu còn lại."""
    for candidate_key in ("text", "body", "content", "message", "comment", "title"):
        val = payload.get(candidate_key)
        if isinstance(val, str) and val.strip():
            return val
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def integration_record_to_obsei_record(
    record: IntegrationRecord,
    *,
    source_type: str = "uip",
    pseudonym_salt: bytes | None = None,
) -> Record:
    """Ánh xạ `IntegrationRecord` của UIP sang `obsei.core.record.Record` mà không mất dữ liệu gốc.

    Tham số:
        record: Bản ghi chuẩn hóa của UIP.
        source_type: Loại nguồn ghi nhận trong `SourceRef` của Obsei.
        pseudonym_salt: Salt tối thiểu 16 bytes để ẩn danh tác giả (nếu có trường `author`).

    Giá trị trả về:
        Thực thể `obsei.core.record.Record` hợp lệ theo lược đồ của `obsei==1.1.1`.
    """
    source_ref = SourceRef(
        type=source_type,
        instance=record.source_id,
        native_id=record.external_id,
    )
    text = _extract_primary_text(record.payload)

    author_obj: Author | None = None
    raw_author = record.payload.get("author") or record.payload.get("author_handle")
    if isinstance(raw_author, str) and raw_author.strip() and pseudonym_salt is not None:
        author_obj = Author(pseudonym=pseudonymize(raw_author, pseudonym_salt))

    rating_val = record.payload.get("rating")
    rating = float(rating_val) if isinstance(rating_val, (int, float)) else None
    lang_val = record.payload.get("lang")
    lang = lang_val if isinstance(lang_val, str) and lang_val.strip() else None

    context: dict[str, str] = {
        _UIP_PAYLOAD_CONTEXT_KEY: json.dumps(record.payload, ensure_ascii=False),
        _UIP_META_CONTEXT_KEY: json.dumps(record.metadata, ensure_ascii=False),
        _UIP_IDS_CONTEXT_KEY: json.dumps(
            {
                "id": record.id,
                "tenant_id": record.tenant_id,
                "workspace_id": record.workspace_id,
                "connection_id": record.connection_id,
                "source_id": record.source_id,
                "external_id": record.external_id,
                "event_type": record.event_type,
                "schema_version": record.schema_version,
                "trace_id": record.trace_id,
            },
            ensure_ascii=False,
        ),
    }

    created_at = (
        record.event_time.astimezone(UTC)
        if record.event_time.tzinfo is not None
        else record.event_time.replace(tzinfo=UTC)
    )
    fetched_at = (
        record.ingested_at.astimezone(UTC)
        if record.ingested_at.tzinfo is not None
        else record.ingested_at.replace(tzinfo=UTC)
    )

    return Record(
        source=source_ref,
        text=text,
        created_at=created_at,
        fetched_at=fetched_at,
        author=author_obj,
        rating=rating,
        lang=lang,
        context=context,
        purpose="feedback-analytics",
    )


def obsei_record_to_integration_record(
    obsei_record: Record,
    *,
    tenant_id: str,
    workspace_id: str,
    connection_id: str,
    event_type: str = "obsei.processed",
    trace_id: str | None = None,
) -> IntegrationRecord:
    """Ánh xạ ngược `obsei.core.record.Record` về `IntegrationRecord` của UIP.

    Mục đích:
        Khôi phục nguyên vẹn payload gốc (nếu đi từ cầu nối UIP) hoặc đóng gói nội dung
        đã được Obsei ẩn danh PII/làm giàu, giữ thông tin `enrichments` trong `metadata`.
    """
    raw_ids = obsei_record.context.get(_UIP_IDS_CONTEXT_KEY)
    parsed_ids: dict[str, Any] = json.loads(raw_ids) if raw_ids else {}

    raw_payload = obsei_record.context.get(_UIP_PAYLOAD_CONTEXT_KEY)
    if raw_payload:
        payload: dict[str, JsonValue] = json.loads(raw_payload)
        # Bảo toàn văn bản đã được Obsei redact PII (nếu payload gốc có trường văn bản)
        for text_key in ("text", "body", "content", "message"):
            if text_key in payload and isinstance(payload[text_key], str):
                payload[text_key] = obsei_record.text
                break
        else:
            payload["text"] = obsei_record.text
    else:
        payload = {"text": obsei_record.text}
        if obsei_record.rating is not None:
            payload["rating"] = obsei_record.rating
        if obsei_record.lang is not None:
            payload["lang"] = obsei_record.lang

    raw_meta = obsei_record.context.get(_UIP_META_CONTEXT_KEY)
    metadata: dict[str, JsonValue] = json.loads(raw_meta) if raw_meta else {}
    metadata["obsei_record_id"] = obsei_record.id
    metadata["obsei_content_hash"] = obsei_record.content_hash
    if obsei_record.author is not None:
        metadata["obsei_author_pseudonym"] = obsei_record.author.pseudonym
    if obsei_record.enrichments:
        metadata["obsei_enrichments"] = {
            key: val.model_dump(mode="json") for key, val in obsei_record.enrichments.items()
        }

    return IntegrationRecord(
        id=str(parsed_ids.get("id") or obsei_record.id),
        tenant_id=str(parsed_ids.get("tenant_id") or tenant_id),
        workspace_id=str(parsed_ids.get("workspace_id") or workspace_id),
        connection_id=str(parsed_ids.get("connection_id") or connection_id),
        source_id=str(parsed_ids.get("source_id") or obsei_record.source.instance),
        external_id=str(parsed_ids.get("external_id") or obsei_record.source.native_id),
        event_type=str(parsed_ids.get("event_type") or event_type),
        event_time=obsei_record.created_at,
        ingested_at=obsei_record.fetched_at,
        payload=payload,
        metadata=metadata,
        trace_id=parsed_ids.get("trace_id") or trace_id,
    )


def compile_obsei_config(
    pipeline: PipelineDefinition,
    *,
    runtime_dir: Path,
    egress_mode: EgressModeLiteral = "air_gapped",
    allowed_hosts: Sequence[str] = (),
    unencrypted_store: bool = False,
) -> ObseiConfig:
    """Biên dịch `PipelineDefinition` thành `obsei.config.ObseiConfig` hợp lệ.

    Lưu ý:
        Tuyệt đối không ghi giá trị bí mật thô (`OBSEI_DB_KEY`, API tokens) vào đối tượng
        `ObseiConfig` / tệp `obsei.yaml`; các tệp DuckDB được cô lập hoàn toàn trong `runtime_dir`.
    """
    duckdb_path = Path(runtime_dir) / "obsei.duckdb"
    safe_name = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in pipeline.name)
    pipeline_name = safe_name or f"pipeline_{pipeline.id}"

    sources_spec: list[dict[str, Any]] = []
    for idx, src in enumerate(pipeline.inputs, start=1):
        src_key = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in src.name)
        sources_spec.append(
            {
                "key": f"{src_key or 'source'}_{idx}",
                "type": "uip_source_bridge",
                "config": {
                    "connector_instance_id": src.id,
                    "connector_definition_id": src.connector_definition_id,
                },
            }
        )

    sinks_spec: list[dict[str, Any]] = []
    for idx, dst in enumerate(pipeline.outputs, start=1):
        dst_key = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in dst.name)
        sinks_spec.append(
            {
                "key": f"{dst_key or 'sink'}_{idx}",
                "type": "uip_sink_bridge",
                "config": {
                    "connector_instance_id": dst.id,
                    "connector_definition_id": dst.connector_definition_id,
                },
            }
        )

    raw_config: dict[str, Any] = {
        "version": 1,
        "store": {
            "path": str(duckdb_path),
            "unencrypted": unencrypted_store,
        },
        "privacy": {"redact": True},
        "egress": {
            "mode": egress_mode,
            "allowed_hosts": sorted(set(allowed_hosts)),
        },
        "pipelines": [
            {
                "name": pipeline_name,
                "sources": sources_spec,
                "sinks": sinks_spec,
            }
        ],
    }
    return ObseiConfig.model_validate(raw_config)
