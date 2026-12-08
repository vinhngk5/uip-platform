"""Đầu nối nguồn đọc tệp JSON hoặc JSON Lines (`json-source`)."""

from __future__ import annotations

import json
from typing import Any

from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    ConnectorConfigError,
    CursorState,
    ReadBatchResult,
)
from uip_plugin_sdk import BaseSourceConnector, parse_config_or_raise, validate_safe_path

from uip_plugin_builtin_core.connectors._helpers import (
    build_record,
    coerce_json_dict,
    normalize_limit,
)
from uip_plugin_builtin_core.schemas import JsonSourceConfig


class JsonSourceConnector(BaseSourceConnector):
    """Đầu nối đọc tệp JSON mảng hoặc JSONL kèm con trỏ theo chỉ số bản ghi."""

    config_model = JsonSourceConfig

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `json-source`."""
        return {
            ConnectorCapability.BATCH_READ,
            ConnectorCapability.PAGINATION,
            ConnectorCapability.INCREMENTAL_SYNC,
            ConnectorCapability.CONNECTION_TEST,
        }

    def _load_items(self, parsed: JsonSourceConfig) -> list[dict[str, Any]]:
        """Đọc và chuẩn hóa danh sách object từ tệp JSON hoặc JSONL."""
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        raw_text = safe_path.read_text(encoding=parsed.encoding).strip()
        if not raw_text:
            return []

        fmt = parsed.format
        if fmt == "auto":
            fmt = "jsonl" if safe_path.suffix.lower() == ".jsonl" else "json"

        if fmt == "jsonl":
            items: list[dict[str, Any]] = []
            for line_no, line in enumerate(raw_text.splitlines(), start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                if not isinstance(obj, dict):
                    raise ConnectorConfigError(
                        message=f"Dòng {line_no} trong tệp JSONL không phải JSON object."
                    )
                items.append(obj)
            return items

        loaded = json.loads(raw_text)
        if isinstance(loaded, dict):
            return [loaded]
        if isinstance(loaded, list):
            return [item if isinstance(item, dict) else {"value": item} for item in loaded]
        raise ConnectorConfigError(message="Tệp JSON nguồn phải là một object hoặc danh sách.")

    def verify_connection(
        self,
        config: Any,
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra tệp JSON/JSONL tồn tại và có cấu trúc hợp lệ."""
        parsed = parse_config_or_raise(JsonSourceConfig, config)
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        if not safe_path.is_file():
            return ConnectionCheckResult(
                ok=False,
                message=f"Không tìm thấy tệp JSON tại '{safe_path}'.",
                error_code="SOURCE_FILE_NOT_FOUND",
            )
        items = self._load_items(parsed)
        return ConnectionCheckResult(
            ok=True,
            message="Kết nối tệp JSON/JSONL thành công.",
            details={"records_available": len(items)},
        )

    def read(
        self,
        config: Any,
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Đọc một lô bản ghi từ tệp JSON/JSONL bắt đầu tại `offset`."""
        parsed = parse_config_or_raise(JsonSourceConfig, config)
        batch_limit = normalize_limit(limit)
        items = self._load_items(parsed)

        raw_offset = cursor.values.get("offset", 0) if cursor is not None else 0
        offset = int(raw_offset) if isinstance(raw_offset, (int, float, str)) else 0

        slice_items = items[offset : offset + batch_limit]
        records = []
        for idx, item in enumerate(slice_items, start=offset):
            ext_id = str(item.get(parsed.id_field) or f"item-{idx}")
            records.append(
                build_record(
                    tenant_id=parsed.tenant_id,
                    workspace_id=parsed.workspace_id,
                    connection_id=parsed.connection_id,
                    source_id=parsed.source_id,
                    external_id=ext_id,
                    event_type=parsed.event_type,
                    payload=coerce_json_dict(item),
                    metadata={"item_index": idx},
                )
            )

        next_offset = offset + len(records)
        return ReadBatchResult(
            records=records,
            next_cursor=CursorState(values={"offset": next_offset}),
            has_more=next_offset < len(items),
        )
