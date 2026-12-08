"""Đầu nối nguồn đọc tệp CSV (`csv-source`)."""

from __future__ import annotations

import csv
from typing import Any

from pydantic import BaseModel, JsonValue
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    CursorState,
    IntegrationRecord,
    ReadBatchResult,
)
from uip_plugin_sdk import BaseSourceConnector, parse_config_or_raise, validate_safe_path

from uip_plugin_builtin_core.connectors._helpers import build_record, normalize_limit
from uip_plugin_builtin_core.schemas import CsvSourceConfig


class CsvSourceConnector(BaseSourceConnector):
    """Đầu nối đọc tệp CSV hỗ trợ phân trang theo offset và bảo vệ chống Path Traversal."""

    config_model = CsvSourceConfig

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `csv-source`."""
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
        """Kiểm tra tệp CSV tồn tại, nằm trong `base_dir` và đọc được tiêu đề cột."""
        parsed = parse_config_or_raise(CsvSourceConfig, config)
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        if not safe_path.is_file():
            return ConnectionCheckResult(
                ok=False,
                message=f"Không tìm thấy tệp CSV tại '{safe_path}'.",
                error_code="SOURCE_FILE_NOT_FOUND",
            )
        with safe_path.open("r", encoding=parsed.encoding, newline="") as handle:
            reader = csv.reader(handle, delimiter=parsed.delimiter)
            headers = next(reader, [])
        return ConnectionCheckResult(
            ok=True,
            message="Kết nối tệp CSV thành công.",
            details={"columns_count": len(headers)},
        )

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Đọc một lô dòng từ tệp CSV bắt đầu sau vị trí `offset` của `cursor`."""
        parsed = parse_config_or_raise(CsvSourceConfig, config)
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        batch_limit = normalize_limit(limit)

        raw_offset = cursor.values.get("offset", 0) if cursor is not None else 0
        offset = int(raw_offset) if isinstance(raw_offset, (int, float, str)) else 0

        records: list[IntegrationRecord] = []
        total_rows = 0
        with safe_path.open("r", encoding=parsed.encoding, newline="") as handle:
            reader = csv.DictReader(handle, delimiter=parsed.delimiter)
            for idx, row in enumerate(reader):
                total_rows = idx + 1
                if idx < offset:
                    continue
                if len(records) >= batch_limit:
                    break
                ext_id = (
                    str(row[parsed.id_column])
                    if parsed.id_column and parsed.id_column in row and row[parsed.id_column]
                    else f"row-{idx}"
                )
                payload: dict[str, JsonValue] = {str(k): v for k, v in row.items()}
                records.append(
                    build_record(
                        tenant_id=parsed.tenant_id,
                        workspace_id=parsed.workspace_id,
                        connection_id=parsed.connection_id,
                        source_id=parsed.source_id,
                        external_id=ext_id,
                        event_type=parsed.event_type,
                        payload=payload,
                        metadata={"row_index": idx, "file_name": safe_path.name},
                    )
                )

        next_offset = offset + len(records)
        has_more = total_rows > next_offset or (len(records) == batch_limit)
        return ReadBatchResult(
            records=records,
            next_cursor=CursorState(values={"offset": next_offset}),
            has_more=has_more,
        )
