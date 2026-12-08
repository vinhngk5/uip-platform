"""Kiểm thử thực thể miền và `IntegrationRecord` trong `uip-core`."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError as PydanticValidationError
from uip_core import (
    ArtifactReference,
    AuditEvent,
    AuditResult,
    Connection,
    ConnectorCapability,
    ConnectorDefinition,
    ConnectorDirection,
    ConnectorInstance,
    ExecutionAttempt,
    ExecutionEngine,
    ExecutionJob,
    IntegrationRecord,
    Permission,
    PipelineDefinition,
    Plugin,
    PluginDocumentation,
    PluginManifest,
    PluginVersion,
    Role,
    Runtime,
    SecretReference,
    Tenant,
    User,
    Worker,
    Workspace,
)
from uip_core.manifest import ConnectorDefinitionSpec


def _sample_manifest() -> PluginManifest:
    """Tạo một PluginManifest mẫu hợp lệ phục vụ kiểm thử thực thể."""
    return PluginManifest(
        plugin_id="uip.builtin.core",
        name="Bộ đầu nối lõi UIP",
        version="0.1.0",
        api_version="1.0.0",
        description="Cung cấp các đầu nối khởi đầu cho nền tảng UIP.",
        author="UIP Core Team",
        entry_point="uip_plugin_builtin_core.plugin:register_plugin",
        connector_definitions=[
            ConnectorDefinitionSpec(
                connector_id="rest-api-source",
                name="Đầu vào REST API",
                version="0.1.0",
                direction=ConnectorDirection.SOURCE,
                capabilities=[ConnectorCapability.PAGINATION, ConnectorCapability.CONNECTION_TEST],
                supported_engines=["obsei", "mock"],
            )
        ],
        supported_engines=["obsei", "mock"],
        documentation=PluginDocumentation(summary="Hướng dẫn sử dụng bộ đầu nối lõi."),
    )


def test_integration_record_valid_and_artifact_ref() -> None:
    """Kiểm tra `IntegrationRecord` hợp lệ với payload JSON và `ArtifactReference`."""
    now = datetime.now(UTC)
    artifact = ArtifactReference(
        uri="s3://uip-artifacts/tenant-1/batch-01.parquet",
        storage_backend="minio",
        content_type="application/octet-stream",
        size_bytes=4096,
        sha256="a" * 64,
    )
    record = IntegrationRecord(
        tenant_id="tnt_01",
        workspace_id="wsp_01",
        connection_id="cnn_01",
        source_id="cin_01",
        external_id="ext-123",
        event_type="customer.feedback",
        event_time=now,
        payload={"text": "Sản phẩm rất tốt", "rating": 5, "tags": ["mobile", "vn"]},
        metadata={"origin": "appstore"},
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        artifact_ref=artifact,
    )
    assert record.id.startswith("rec_")
    assert record.schema_version == "1.0"
    assert record.artifact_ref == artifact


def test_integration_record_rejects_naive_datetime() -> None:
    """Kiểm tra `IntegrationRecord` từ chối mốc thời gian không có múi giờ."""
    naive = datetime(2026, 12, 8, 10, 0, 0)
    with pytest.raises(PydanticValidationError):
        IntegrationRecord(
            tenant_id="tnt_01",
            workspace_id="wsp_01",
            connection_id="cnn_01",
            source_id="cin_01",
            external_id="ext-1",
            event_type="feedback",
            event_time=naive,
            payload={"text": "hello"},
        )


def test_all_19_domain_entities_instantiate_cleanly() -> None:
    """Đảm bảo tất cả 19 thực thể miền cốt lõi khởi tạo và validate đúng kiểu."""
    tenant = Tenant(slug="acme-vn", name="Công ty ACME Việt Nam")
    workspace = Workspace(tenant_id=tenant.id, slug="prod", name="Không gian Sản xuất")
    perm = Permission(code="pipeline:deploy", description="Triển khai pipeline")
    role = Role(tenant_id=tenant.id, name="Nhà phát triển", permissions={perm.code})
    user = User(tenant_id=tenant.id, email="dev@acme.vn", display_name="Nguyễn Văn A")
    manifest = _sample_manifest()
    plugin = Plugin(
        plugin_id=manifest.plugin_id,
        name=manifest.name,
        author=manifest.author,
        description=manifest.description,
    )
    plugin_ver = PluginVersion(
        plugin_id=plugin.plugin_id,
        version="0.1.0",
        manifest=manifest,
        artifact_uri="s3://uip-wheels/uip_plugin_builtin_core-0.1.0-py3-none-any.whl",
        artifact_sha256="b" * 64,
    )
    conn_def = ConnectorDefinition(
        plugin_version_id=plugin_ver.id,
        connector_id="rest-api-source",
        name="Đầu vào REST API",
        version="0.1.0",
        direction=ConnectorDirection.SOURCE,
        capabilities={ConnectorCapability.PAGINATION},
        supported_engines=["obsei", "mock"],
    )
    secret_ref = SecretReference(
        tenant_id=tenant.id,
        provider="docker_secrets",
        secret_key="acme_rest_token",
    )
    connection = Connection(
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        name="Kết nối API Phản hồi",
        connector_definition_id=conn_def.id,
        endpoint_config={"base_url": "https://api.example.vn"},
        secret_ref_ids=[secret_ref.id],
    )
    conn_instance = ConnectorInstance(
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        connector_definition_id=conn_def.id,
        connection_id=connection.id,
        name="Nguồn phản hồi hàng ngày",
        direction=ConnectorDirection.SOURCE,
        config={"path": "/v1/reviews"},
    )
    pipeline = PipelineDefinition(
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        name="Pipeline Phản hồi Khách hàng",
        inputs=[conn_instance],
    )
    engine = ExecutionEngine(engine_type="obsei", name="Obsei 1.x", version="1.1.1")
    runtime = Runtime(
        engine_type="obsei",
        image_repository="uip/obsei-runtime",
        image_tag="1.1.1",
        image_digest=f"sha256:{'c' * 64}",
        included_plugins=[plugin.plugin_id],
        is_approved=True,
    )
    worker = Worker(hostname="worker-01", queues=["pipeline_jobs", "diagnostics"])
    job = ExecutionJob(
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        pipeline_id=pipeline.id,
        pipeline_version=pipeline.version,
        engine_type=engine.engine_type,
        idempotency_key="idem-001",
    )
    attempt = ExecutionAttempt(
        job_id=job.id,
        tenant_id=tenant.id,
        attempt_number=1,
        worker_id=worker.id,
        runtime_id=runtime.id,
    )
    record = IntegrationRecord(
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        connection_id=connection.id,
        source_id=conn_instance.id,
        external_id="item-1",
        event_type="review.created",
        event_time=datetime.now(UTC),
        payload={"content": "Ổn định"},
    )
    audit = AuditEvent(
        tenant_id=tenant.id,
        actor_id=user.id,
        resource="pipeline",
        resource_id=pipeline.id,
        action="pipeline:create",
        result=AuditResult.SUCCESS,
    )

    assert len(role.permissions) == 1
    assert audit.result == AuditResult.SUCCESS
    assert attempt.job_id == job.id
    assert record.connection_id == connection.id


def test_runtime_rejects_invalid_image_digest() -> None:
    """Kiểm tra `Runtime` từ chối digest không đúng định dạng `sha256:<64 hex>`."""
    with pytest.raises(PydanticValidationError):
        Runtime(
            engine_type="obsei",
            image_repository="uip/obsei-runtime",
            image_tag="latest",
            image_digest="invalid-digest",
        )
