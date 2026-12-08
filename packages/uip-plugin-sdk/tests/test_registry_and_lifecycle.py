"""Kiểm thử Plugin Discovery, SHA-256, vòng đời 8 trạng thái và mở rộng không sửa `uip-core`."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, Field
from uip_core import (
    CompatibilitySpec,
    ConnectionCheckResult,
    ConnectorCapability,
    ConnectorDefinitionSpec,
    ConnectorDirection,
    CursorState,
    DeliveryResult,
    IntegrationRecord,
    IntegrityVerificationError,
    PluginDocumentation,
    PluginManifest,
    PluginNotApprovedError,
    PluginState,
    ReadBatchResult,
)
from uip_plugin_sdk import (
    BaseSinkConnector,
    BaseSourceConnector,
    PluginDiscovery,
    PluginPackage,
    PluginRegistry,
    compute_file_sha256,
    parse_config_or_raise,
    verify_artifact_sha256,
)


class _CustomConfig(BaseModel):
    prefix: str = Field(min_length=1)


class _CustomMemorySource(BaseSourceConnector):
    """Đầu nối nguồn tùy chỉnh hoàn toàn mới để chứng minh không cần sửa `uip-core`."""

    config_model = _CustomConfig

    def capabilities(self) -> set[ConnectorCapability]:
        return {ConnectorCapability.BATCH_READ, ConnectorCapability.CONNECTION_TEST}

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        parsed = parse_config_or_raise(_CustomConfig, config)
        return ConnectionCheckResult(ok=True, message=f"Sẵn sàng với prefix {parsed.prefix}.")

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        parsed = parse_config_or_raise(_CustomConfig, config)
        rec = IntegrationRecord(
            tenant_id="tnt_custom",
            workspace_id="wsp_custom",
            connection_id="cnn_custom",
            source_id="cin_custom",
            external_id="custom-1",
            event_type="custom.event",
            event_time=datetime.now(UTC),
            payload={"prefix": parsed.prefix},
        )
        return ReadBatchResult(records=[rec], next_cursor=CursorState(values={"done": True}))


class _CustomMemorySink(BaseSinkConnector):
    """Đầu nối đích tùy chỉnh chứng minh mở rộng đa đầu ra không chạm `uip-core`."""

    config_model = _CustomConfig

    def __init__(self) -> None:
        self.written: list[IntegrationRecord] = []

    def capabilities(self) -> set[ConnectorCapability]:
        return {ConnectorCapability.BATCH_WRITE, ConnectorCapability.CONNECTION_TEST}

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        parse_config_or_raise(_CustomConfig, config)
        return ConnectionCheckResult(ok=True, message="Đầu nối đích tùy chỉnh sẵn sàng.")

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        parse_config_or_raise(_CustomConfig, config)
        self.written.extend(records)
        return DeliveryResult(written_count=len(records))


def build_custom_plugin_package() -> PluginPackage:
    """Factory entry point giả lập của một plugin bên thứ ba."""
    manifest = PluginManifest(
        plugin_id="acme.custom.connector",
        name="Plugin Tùy Chỉnh ACME",
        version="0.2.0",
        api_version="1.0.0",
        description="Plugin bên thứ ba chứng minh khả năng mở rộng không sửa uip-core.",
        author="ACME Dev",
        entry_point="acme_plugin:register",
        connector_definitions=[
            ConnectorDefinitionSpec(
                connector_id="custom-mem-source",
                name="Nguồn Bộ Nhớ",
                version="0.2.0",
                direction=ConnectorDirection.SOURCE,
                capabilities=[ConnectorCapability.BATCH_READ, ConnectorCapability.CONNECTION_TEST],
                configuration_schema=_CustomConfig.model_json_schema(),
                supported_engines=["mock"],
            ),
            ConnectorDefinitionSpec(
                connector_id="custom-mem-sink",
                name="Đích Bộ Nhớ",
                version="0.2.0",
                direction=ConnectorDirection.SINK,
                capabilities=[ConnectorCapability.BATCH_WRITE, ConnectorCapability.CONNECTION_TEST],
                configuration_schema=_CustomConfig.model_json_schema(),
                supported_engines=["mock"],
            ),
        ],
        supported_engines=["mock"],
        documentation=PluginDocumentation(summary="Tài liệu plugin tùy chỉnh."),
        compatibility=CompatibilitySpec(min_core_api_version="1.0.0", max_core_api_version="1.9.9"),
    )
    return PluginPackage(
        manifest=manifest,
        source_factories={"custom-mem-source": _CustomMemorySource},
        sink_factories={"custom-mem-sink": _CustomMemorySink},
    )


def test_sha256_integrity_verification(tmp_path: Path) -> None:
    """Kiểm tra tính toán và đối chiếu SHA-256 artifact phát hiện đúng sai lệch."""
    wheel = tmp_path / "dummy.whl"
    wheel.write_bytes(b"wheel-content-v1")
    digest = compute_file_sha256(wheel)
    assert len(digest) == 64
    assert verify_artifact_sha256(wheel, digest) == digest

    with pytest.raises(IntegrityVerificationError) as exc_info:
        verify_artifact_sha256(wheel, "0" * 64)
    assert exc_info.value.error_code == "ARTIFACT_INTEGRITY_ERROR"


def test_entry_point_discovery_lifecycle_and_unapproved_blocking(tmp_path: Path) -> None:
    """Kiểm chứng khám phá entry point, tách biệt INSTALLED/ENABLED và chặn plugin chưa duyệt."""
    ep = EntryPoint(
        name="acme-custom",
        value=f"{__name__}:build_custom_plugin_package",
        group="uip.plugins",
    )
    discovery = PluginDiscovery(discover_fn=lambda _group: [ep])
    discovered = discovery.discover_packages()
    assert len(discovered) == 1
    pkg = discovered[0]

    artifact = tmp_path / "acme_custom-0.2.0-py3-none-any.whl"
    artifact.write_bytes(b"acme-wheel")
    sha256 = compute_file_sha256(artifact)

    registry = PluginRegistry()
    pv = registry.register_package(
        pkg,
        artifact_uri=f"s3://uip-wheels/{artifact.name}",
        artifact_sha256=sha256,
    )
    assert pv.state == PluginState.DISCOVERED

    pv = registry.validate_version(pkg.manifest.plugin_id, pkg.manifest.version)
    assert pv.state == PluginState.VALIDATED

    # Từ chối phê duyệt nếu SHA-256 sai
    with pytest.raises(IntegrityVerificationError):
        registry.approve_version(
            pkg.manifest.plugin_id,
            pkg.manifest.version,
            actor_id="platform_admin",
            expected_sha256="f" * 64,
        )

    pv = registry.approve_version(
        pkg.manifest.plugin_id,
        pkg.manifest.version,
        actor_id="platform_admin",
        expected_sha256=sha256,
    )
    assert pv.state == PluginState.APPROVED

    # Tách biệt INSTALLED và ENABLED: khi mới INSTALLED vẫn KHÔNG được thực thi
    pv = registry.install_version(pkg.manifest.plugin_id, pkg.manifest.version)
    assert pv.state == PluginState.INSTALLED
    assert registry.list_connector_definitions(enabled_only=True) == []

    src_def = registry.find_definition_by_connector_id("custom-mem-source")
    with pytest.raises(PluginNotApprovedError) as exc_info:
        registry.instantiate_source(src_def.id)
    assert exc_info.value.error_code == "PLUGIN_NOT_APPROVED"

    # Sau khi ENABLED mới tạo Connection, ConnectorInstance và chạy được
    pv = registry.enable_version(pkg.manifest.plugin_id, pkg.manifest.version)
    assert pv.state == PluginState.ENABLED
    assert len(registry.list_connector_definitions(enabled_only=True)) == 2

    conn = registry.register_connection(
        tenant_id="tnt_custom",
        workspace_id="wsp_custom",
        name="Kết nối ACME",
        connector_definition_id=src_def.id,
        endpoint_config={"prefix": "acme"},
    )
    health = registry.check_connection_health(conn.id)
    assert health.ok is True

    inst = registry.create_connector_instance(
        tenant_id="tnt_custom",
        workspace_id="wsp_custom",
        connector_definition_id=src_def.id,
        connection_id=conn.id,
        name="Đầu vào ACME",
        config={},
    )
    assert inst.connection_id == conn.id

    source = registry.instantiate_source(src_def.id)
    batch = source.read(conn.endpoint_config)
    assert len(batch.records) == 1
    assert batch.records[0].payload["prefix"] == "acme"

    # Khi DISABLED lại, mọi thực thi phải bị chặn
    registry.disable_version(pkg.manifest.plugin_id, pkg.manifest.version)
    with pytest.raises(PluginNotApprovedError):
        registry.instantiate_source(src_def.id)
