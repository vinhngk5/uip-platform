"""Đầu nối đích ghi bản ghi ra tệp JSON Lines (`jsonl-sink`)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    DeliveryResult,
    IntegrationRecord,
)
from uip_plugin_sdk import BaseSinkConnector, parse_config_or_raise, validate_safe_path

from uip_plugin_builtin_core.schemas import JsonlSinkConfig


class JsonlSinkConnector(BaseSinkConnector):
    """Đầu nối ghi lô `IntegrationRecord` ra tệp JSONL, chống Path Traversal và trùng lặp."""

    config_model = JsonlSinkConfig

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `jsonl-sink`."""
        return {
            ConnectorCapability.BATCH_WRITE,
            ConnectorCapability.CONNECTION_TEST,
            ConnectorCapability.IDEMPOTENT_DELIVERY,
        }

    def _idempotency_index_path(self, target_path: Path) -> Path:
        """Đường dẫn tệp phụ theo dõi các `idempotency_key` đã ghi thành công."""
        return target_path.with_name(f".{target_path.name}.idempotency")

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra thư mục đích hợp lệ và có quyền tạo/ghi tệp JSONL."""
        parsed = parse_config_or_raise(JsonlSinkConfig, config)
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        if not safe_path.parent.exists() and not parsed.create_dirs:
            return ConnectionCheckResult(
                ok=False,
                message=f"Thư mục chứa tệp đích '{safe_path.parent}' không tồn tại.",
                error_code="SINK_DIRECTORY_NOT_FOUND",
            )
        return ConnectionCheckResult(ok=True, message="Đầu nối đích JSONL sẵn sàng ghi dữ liệu.")

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        """Ghi danh sách `IntegrationRecord` vào tệp JSONL, bỏ qua nếu trùng `idempotency_key`."""
        parsed = parse_config_or_raise(JsonlSinkConfig, config)
        safe_path = validate_safe_path(parsed.file_path, parsed.base_dir)
        if parsed.create_dirs:
            safe_path.parent.mkdir(parents=True, exist_ok=True)

        idem_file = self._idempotency_index_path(safe_path)
        seen_keys: set[str] = set()
        if idempotency_key is not None and idem_file.is_file():
            seen_keys = {
                line.strip()
                for line in idem_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            if idempotency_key in seen_keys:
                return DeliveryResult(written_count=0, skipped_count=len(records))

        lines = [
            json.dumps(record.model_dump(mode="json"), ensure_ascii=False) for record in records
        ]
        if lines:
            with safe_path.open("a", encoding=parsed.encoding) as handle:
                handle.write("\n".join(lines) + "\n")

        if idempotency_key is not None:
            with idem_file.open("a", encoding="utf-8") as handle:
                handle.write(f"{idempotency_key}\n")

        return DeliveryResult(written_count=len(records), skipped_count=0, failed_count=0)
