"""Cầu nối giữa UIP Connectors/Plugin Registry và giao thức nội bộ của Obsei 1.x."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any, ClassVar

from obsei.core.context import Context
from obsei.core.plugin import Catalog, PluginFactory, factory
from obsei.core.protocols import Cursor, SinkResult
from obsei.core.record import Record
from obsei.core.registry import Registry as ObseiRegistry
from pydantic import BaseModel, ConfigDict
from uip_core import (
    ConnectorInstance,
    CursorState,
    IntegrationRecord,
    SinkConnector,
    SourceConnector,
)

from uip_engine_obsei.mappers import (
    integration_record_to_obsei_record,
    obsei_record_to_integration_record,
)


class _BridgePluginConfig(BaseModel):
    """Cấu hình tối thiểu để đăng ký cầu nối đầu nối UIP vào Obsei Registry."""

    model_config = ConfigDict(extra="forbid")

    connector_instance_id: str
    connector_definition_id: str


class UipSourceToObseiBridge:
    """Bộ chuyển đổi bọc `SourceConnector` của UIP thành `obsei.core.protocols.Source`."""

    name: ClassVar[str] = "uip_source_bridge"

    def __init__(
        self,
        *,
        connector: SourceConnector,
        instance: ConnectorInstance,
        secrets: dict[str, str] | None = None,
        batch_limit: int = 100,
        pseudonym_salt: bytes | None = None,
    ) -> None:
        self._connector = connector
        self._instance = instance
        self._secrets = secrets
        self._batch_limit = batch_limit
        self._pseudonym_salt = pseudonym_salt

    def fetch(self, cursor: Cursor | None) -> Iterator[tuple[Record, Cursor]]:
        """Đọc dữ liệu từ `SourceConnector` của UIP và ánh xạ sang `(obsei.Record, Cursor)`."""
        uip_cursor = CursorState(values=dict(cursor)) if cursor is not None else None
        batch = self._connector.read(
            dict(self._instance.config),
            cursor=uip_cursor,
            limit=self._batch_limit,
            secrets=self._secrets,
        )
        next_cursor: Cursor = (
            {
                str(k): v
                for k, v in batch.next_cursor.values.items()
                if isinstance(v, (str, int, float, bool)) or v is None
            }
            if batch.next_cursor is not None
            else (dict(cursor) if cursor is not None else {})
        )
        for rec in batch.records:
            obsei_rec = integration_record_to_obsei_record(
                rec,
                source_type=self._instance.connector_definition_id,
                pseudonym_salt=self._pseudonym_salt,
            )
            yield obsei_rec, next_cursor


class UipSinkToObseiBridge:
    """Bộ chuyển đổi bọc `SinkConnector` của UIP thành `obsei.core.protocols.Sink` & `Verifies`."""

    name: ClassVar[str] = "uip_sink_bridge"

    def __init__(
        self,
        *,
        connector: SinkConnector,
        instance: ConnectorInstance,
        tenant_id: str,
        workspace_id: str,
        secrets: dict[str, str] | None = None,
        idempotency_prefix: str | None = None,
    ) -> None:
        self._connector = connector
        self._instance = instance
        self._tenant_id = tenant_id
        self._workspace_id = workspace_id
        self._secrets = secrets
        self._idempotency_prefix = idempotency_prefix
        self._pipeline_name = "uip"
        self._sink_key = instance.name

    def bind(self, pipeline: str, key: str) -> None:
        """Nhận tên pipeline và sink key khi `obsei.pipeline.Pipeline` khởi tạo."""
        self._pipeline_name = pipeline
        self._sink_key = key

    def verify(self) -> None:
        """Ủy quyền `verify_connection()` của UIP `SinkConnector` cho giao thức `Verifies`."""
        check = self._connector.verify_connection(
            dict(self._instance.config),
            secrets=self._secrets,
        )
        if not check.ok:
            raise RuntimeError(check.message)

    def send(self, batch: Sequence[Record]) -> SinkResult:
        """Chuyển đổi lô `obsei.core.record.Record` về `IntegrationRecord` và gọi `write()`."""
        if not batch:
            return SinkResult(sent=0, skipped=0)
        uip_records: list[IntegrationRecord] = [
            obsei_record_to_integration_record(
                rec,
                tenant_id=self._tenant_id,
                workspace_id=self._workspace_id,
                connection_id=self._instance.connection_id or self._instance.id,
            )
            for rec in batch
        ]
        idem_key: str | None = None
        if self._idempotency_prefix is not None:
            idem_key = f"{self._idempotency_prefix}:{self._sink_key}:{batch[0].id}"
        res = self._connector.write(
            dict(self._instance.config),
            uip_records,
            idempotency_key=idem_key,
            secrets=self._secrets,
        )
        return SinkResult(
            sent=res.written_count,
            skipped=res.skipped_count,
            errors=list(res.errors),
        )


class ObseiPluginBridge:
    """Lớp cầu nối tách biệt giữa UIP Plugin Registry và `obsei.core.registry.Registry`.

    Mục đích:
        Đăng ký các kiểu cầu nối `uip_source_bridge` / `uip_sink_bridge` vào một thực thể
        `obsei.core.registry.Registry` cô lập mà không chỉnh sửa mã nguồn Obsei hay trộn lẫn
        bảng trạng thái 8 bước của UIP vào Obsei.
    """

    def create_isolated_registry(
        self,
        *,
        sources: Mapping[str, UipSourceToObseiBridge] | None = None,
        sinks: Mapping[str, UipSinkToObseiBridge] | None = None,
    ) -> ObseiRegistry:
        """Tạo `obsei.core.registry.Registry` mới và đăng ký các cầu nối nguồn/đích UIP."""
        reg = ObseiRegistry()
        if sources:
            first_source = next(iter(sources.values()))
            src_factory: PluginFactory[_BridgePluginConfig, Any] = factory(
                _BridgePluginConfig,
                lambda cfg, _ctx: sources[cfg.connector_instance_id],
                Catalog(
                    title="UIP Source Bridge",
                    category="data",
                    status="verified",
                    docs_url="https://uip.local/docs/connectors",
                ),
            )
            reg.add_source(first_source.name, src_factory, replace=True)

        if sinks:
            first_sink = next(iter(sinks.values()))
            sink_factory: PluginFactory[_BridgePluginConfig, Any] = factory(
                _BridgePluginConfig,
                lambda cfg, _ctx: sinks[cfg.connector_instance_id],
                Catalog(
                    title="UIP Sink Bridge",
                    category="data",
                    status="verified",
                    docs_url="https://uip.local/docs/connectors",
                ),
            )
            reg.add_sink(first_sink.name, sink_factory, replace=True)

        return reg

    @staticmethod
    def build_obsei_context(
        *,
        egress_mode: str = "air_gapped",
        pseudonym_salt: bytes | None = None,
    ) -> Context:
        """Khởi tạo `obsei.core.context.Context` an toàn cho phiên chạy runtime."""
        from obsei.llm.egress import EgressPolicy

        policy = EgressPolicy.model_validate({"mode": egress_mode, "allowed_hosts": frozenset()})
        return Context(egress=policy, salt=pseudonym_salt)
