"""Đầu nối đích ghi bản ghi vào cơ sở dữ liệu SQLite (`sql-sink`)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    DeliveryResult,
    IntegrationRecord,
)
from uip_plugin_sdk import BaseSinkConnector, parse_config_or_raise, validate_safe_path

from uip_plugin_builtin_core.schemas import SqlSinkConfig


class SqlSinkConnector(BaseSinkConnector):
    """Đầu nối ghi lô `IntegrationRecord` vào bảng SQLite kèm chống ghi trùng `idempotency_key`."""

    config_model = SqlSinkConfig

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `sql-sink`."""
        return {
            ConnectorCapability.BATCH_WRITE,
            ConnectorCapability.CONNECTION_TEST,
            ConnectorCapability.IDEMPOTENT_DELIVERY,
        }

    def _ensure_schema(self, conn: sqlite3.Connection, table_name: str) -> None:
        """Tạo bảng đích và bảng theo dõi `idempotency_key` nếu chưa tồn tại."""
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                connection_id TEXT NOT NULL,
                source_id TEXT NOT NULL,
                external_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_time TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                metadata_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS _uip_sink_idempotency (
                table_name TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                PRIMARY KEY (table_name, idempotency_key)
            )
            """
        )

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra tệp SQLite đích hợp lệ và có thể khởi tạo bảng."""
        parsed = parse_config_or_raise(SqlSinkConfig, config)
        safe_db = validate_safe_path(parsed.db_path, parsed.base_dir)
        safe_db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(safe_db) as conn:
            self._ensure_schema(conn, parsed.table_name)
        return ConnectionCheckResult(ok=True, message="Kết nối đầu nối đích SQL thành công.")

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        """Ghi lô `IntegrationRecord` vào SQLite trong một giao dịch nguyên tử."""
        parsed = parse_config_or_raise(SqlSinkConfig, config)
        safe_db = validate_safe_path(parsed.db_path, parsed.base_dir)
        safe_db.parent.mkdir(parents=True, exist_ok=True)

        with sqlite3.connect(safe_db) as conn:
            self._ensure_schema(conn, parsed.table_name)
            if idempotency_key is not None:
                exists = conn.execute(
                    "SELECT 1 FROM _uip_sink_idempotency WHERE table_name=? AND idempotency_key=?",
                    (parsed.table_name, idempotency_key),
                ).fetchone()
                if exists is not None:
                    return DeliveryResult(written_count=0, skipped_count=len(records))

            rows = [
                (
                    rec.id,
                    rec.tenant_id,
                    rec.workspace_id,
                    rec.connection_id,
                    rec.source_id,
                    rec.external_id,
                    rec.event_type,
                    rec.event_time.isoformat(),
                    json.dumps(rec.payload, ensure_ascii=False),
                    json.dumps(rec.metadata, ensure_ascii=False),
                )
                for rec in records
            ]
            if rows:
                conn.executemany(
                    f"""
                    INSERT OR REPLACE INTO {parsed.table_name} (
                        id, tenant_id, workspace_id, connection_id, source_id,
                        external_id, event_type, event_time, payload_json, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            if idempotency_key is not None:
                conn.execute(
                    "INSERT INTO _uip_sink_idempotency (table_name, idempotency_key) VALUES (?, ?)",
                    (parsed.table_name, idempotency_key),
                )

        return DeliveryResult(written_count=len(records), skipped_count=0, failed_count=0)
