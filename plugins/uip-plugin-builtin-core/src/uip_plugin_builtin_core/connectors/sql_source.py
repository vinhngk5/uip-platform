"""Đầu nối nguồn truy vấn cơ sở dữ liệu SQLite (`sql-source`)."""

from __future__ import annotations

import sqlite3
from typing import Any

from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    CursorState,
    ReadBatchResult,
)
from uip_plugin_sdk import BaseSourceConnector, parse_config_or_raise, validate_safe_path

from uip_plugin_builtin_core.connectors._helpers import (
    build_record,
    coerce_json_dict,
    normalize_limit,
)
from uip_plugin_builtin_core.schemas import SqlSourceConfig


class SqlSourceConnector(BaseSourceConnector):
    """Đầu nối đọc dữ liệu từ bảng SQLite với truy vấn tham số hóa và con trỏ tăng dần."""

    config_model = SqlSourceConfig

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `sql-source`."""
        return {
            ConnectorCapability.BATCH_READ,
            ConnectorCapability.PAGINATION,
            ConnectorCapability.INCREMENTAL_SYNC,
            ConnectorCapability.CONNECTION_TEST,
        }

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra tệp SQLite tồn tại và bảng nguồn hợp lệ."""
        parsed = parse_config_or_raise(SqlSourceConfig, config)
        safe_db = validate_safe_path(parsed.db_path, parsed.base_dir)
        if not safe_db.is_file():
            return ConnectionCheckResult(
                ok=False,
                message=f"Không tìm thấy cơ sở dữ liệu SQLite tại '{safe_db}'.",
                error_code="SQL_DB_NOT_FOUND",
            )
        with sqlite3.connect(safe_db) as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (parsed.table_name,),
            ).fetchone()
        if row is None:
            return ConnectionCheckResult(
                ok=False,
                message=f"Không tìm thấy bảng '{parsed.table_name}' trong SQLite.",
                error_code="SQL_TABLE_NOT_FOUND",
            )
        return ConnectionCheckResult(ok=True, message="Kết nối cơ sở dữ liệu SQL thành công.")

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Truy vấn lô bản ghi từ SQLite theo `cursor_column > last_value`."""
        parsed = parse_config_or_raise(SqlSourceConfig, config)
        safe_db = validate_safe_path(parsed.db_path, parsed.base_dir)
        batch_limit = normalize_limit(limit)

        select_cols = ", ".join(parsed.columns) if parsed.columns else "*"
        last_cursor_val = cursor.values.get("last_value") if cursor is not None else None

        with sqlite3.connect(safe_db) as conn:
            conn.row_factory = sqlite3.Row
            if last_cursor_val is None:
                query = (
                    f"SELECT {select_cols} FROM {parsed.table_name} "
                    f"ORDER BY {parsed.cursor_column} ASC LIMIT ?"
                )
                rows = conn.execute(query, (batch_limit,)).fetchall()
            else:
                query = (
                    f"SELECT {select_cols} FROM {parsed.table_name} "
                    f"WHERE {parsed.cursor_column} > ? "
                    f"ORDER BY {parsed.cursor_column} ASC LIMIT ?"
                )
                rows = conn.execute(query, (last_cursor_val, batch_limit)).fetchall()

        records = []
        next_cursor_val: Any = last_cursor_val
        for row in rows:
            row_dict = dict(row)
            next_cursor_val = row_dict.get(parsed.cursor_column, next_cursor_val)
            ext_id = str(row_dict.get(parsed.id_column) or next_cursor_val)
            records.append(
                build_record(
                    tenant_id=parsed.tenant_id,
                    workspace_id=parsed.workspace_id,
                    connection_id=parsed.connection_id,
                    source_id=parsed.source_id,
                    external_id=ext_id,
                    event_type=parsed.event_type,
                    payload=coerce_json_dict(row_dict),
                    metadata={"table": parsed.table_name},
                )
            )

        return ReadBatchResult(
            records=records,
            next_cursor=CursorState(values={"last_value": next_cursor_val}),
            has_more=len(records) == batch_limit,
        )
