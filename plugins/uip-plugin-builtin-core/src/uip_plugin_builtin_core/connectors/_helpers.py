"""Các hàm tiện ích dùng chung cho các đầu nối trong `uip-plugin-builtin-core`."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import JsonValue
from uip_core import ConnectorConfigError, IntegrationRecord


def build_auth_headers(
    *,
    auth_type: str,
    secret_key_name: str,
    api_key_header: str,
    secrets: dict[str, str] | None,
) -> dict[str, str]:
    """Tạo HTTP headers xác thực từ từ điển `secrets` mà không lưu vào cấu hình."""
    if auth_type == "none":
        return {}
    token = (secrets or {}).get(secret_key_name, "").strip()
    if not token:
        raise ConnectorConfigError(
            message=(
                f"Thiếu khóa bí mật '{secret_key_name}' cho phương thức xác thực '{auth_type}'."
            ),
            error_code="SECRET_RESOLUTION_FAILED",
            details={"secret_key_name": secret_key_name, "auth_type": auth_type},
        )
    if auth_type == "bearer":
        return {"Authorization": f"Bearer {token}"}
    return {api_key_header: token}


def normalize_limit(limit: int | None, default: int = 100) -> int:
    """Chuẩn hóa giới hạn kích thước lô đọc."""
    if limit is None:
        return default
    if limit < 1:
        raise ConnectorConfigError(
            message="Tham số 'limit' phải lớn hơn hoặc bằng 1.",
            details={"limit": limit},
        )
    return limit


def build_record(
    *,
    tenant_id: str,
    workspace_id: str,
    connection_id: str,
    source_id: str,
    external_id: str,
    event_type: str,
    payload: dict[str, JsonValue],
    metadata: dict[str, JsonValue] | None = None,
) -> IntegrationRecord:
    """Khởi tạo `IntegrationRecord` chuẩn hóa với mốc thời gian UTC."""
    return IntegrationRecord(
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        connection_id=connection_id,
        source_id=source_id,
        external_id=external_id,
        event_type=event_type,
        event_time=datetime.now(UTC),
        payload=payload,
        metadata=metadata or {},
    )


def coerce_json_dict(raw: dict[str, Any]) -> dict[str, JsonValue]:
    """Chuyển từ điển bất kỳ sang kiểu JSON tương thích an toàn."""
    result: dict[str, JsonValue] = {}
    for key, val in raw.items():
        if isinstance(val, (str, int, float, bool)) or val is None:
            result[str(key)] = val
        elif isinstance(val, list):
            result[str(key)] = [
                item if isinstance(item, (str, int, float, bool)) or item is None else str(item)
                for item in val
            ]
        elif isinstance(val, dict):
            result[str(key)] = coerce_json_dict(val)
        else:
            result[str(key)] = str(val)
    return result
