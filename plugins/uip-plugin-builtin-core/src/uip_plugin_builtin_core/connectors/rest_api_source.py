"""Đầu nối nguồn thu thập dữ liệu từ REST API JSON qua `httpx` (`rest-api-source`)."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    ConnectorConfigError,
    CursorState,
    ReadBatchResult,
)
from uip_plugin_sdk import BaseSourceConnector, parse_config_or_raise, validate_safe_url

from uip_plugin_builtin_core.connectors._helpers import (
    build_auth_headers,
    build_record,
    coerce_json_dict,
    normalize_limit,
)
from uip_plugin_builtin_core.schemas import RestApiSourceConfig


class RestApiSourceConnector(BaseSourceConnector):
    """Đầu nối nguồn REST API với kiểm tra chống SSRF, phân trang và xác thực `secrets`."""

    config_model = RestApiSourceConfig

    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `rest-api-source`."""
        return {
            ConnectorCapability.BATCH_READ,
            ConnectorCapability.PAGINATION,
            ConnectorCapability.INCREMENTAL_SYNC,
            ConnectorCapability.CONNECTION_TEST,
        }

    def _build_client(self, parsed: RestApiSourceConfig) -> httpx.Client:
        validate_safe_url(parsed.base_url, allow_private_network=parsed.allow_private_network)
        return httpx.Client(
            base_url=parsed.base_url.rstrip("/"),
            timeout=parsed.timeout_seconds,
            transport=self._transport,
            follow_redirects=False,
        )

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra REST endpoint phản hồi HTTP 2xx bằng yêu cầu `limit=1`."""
        parsed = parse_config_or_raise(RestApiSourceConfig, config)
        headers = build_auth_headers(
            auth_type=parsed.auth_type,
            secret_key_name=parsed.secret_key_name,
            api_key_header=parsed.api_key_header,
            secrets=secrets,
        )
        try:
            with self._build_client(parsed) as client:
                response = client.get(
                    parsed.endpoint_path,
                    params={parsed.page_param: 1, parsed.page_size_param: 1},
                    headers=headers,
                )
        except httpx.HTTPError as exc:
            return ConnectionCheckResult(
                ok=False,
                message=f"Lỗi kết nối tới REST API: {exc}",
                error_code="REST_API_CONNECTION_ERROR",
            )

        if response.is_success:
            return ConnectionCheckResult(
                ok=True,
                message="Kết nối REST API thành công.",
                details={"status_code": response.status_code},
            )
        return ConnectionCheckResult(
            ok=False,
            message=f"REST API trả về mã lỗi HTTP {response.status_code}.",
            error_code="REST_API_HTTP_ERROR",
            details={"status_code": response.status_code},
        )

    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult:
        """Đọc một trang dữ liệu từ REST API theo con trỏ `page`."""
        parsed = parse_config_or_raise(RestApiSourceConfig, config)
        batch_limit = normalize_limit(limit, default=parsed.default_limit)
        headers = build_auth_headers(
            auth_type=parsed.auth_type,
            secret_key_name=parsed.secret_key_name,
            api_key_header=parsed.api_key_header,
            secrets=secrets,
        )

        raw_page = cursor.values.get("page", 1) if cursor is not None else 1
        page = int(raw_page) if isinstance(raw_page, (int, float, str)) else 1

        with self._build_client(parsed) as client:
            response = client.get(
                parsed.endpoint_path,
                params={parsed.page_param: page, parsed.page_size_param: batch_limit},
                headers=headers,
            )
        if not response.is_success:
            raise ConnectorConfigError(
                message=f"Yêu cầu REST API thất bại với mã HTTP {response.status_code}.",
                error_code="REST_API_HTTP_ERROR",
                details={"status_code": response.status_code},
            )

        body = response.json()
        if isinstance(body, list):
            raw_items = body
            has_more = len(raw_items) == batch_limit
        elif isinstance(body, dict):
            key = parsed.items_key or "items"
            candidate = body.get(key, [])
            if not isinstance(candidate, list):
                raise ConnectorConfigError(
                    message=f"Trường '{key}' trong phản hồi JSON không phải danh sách."
                )
            raw_items = candidate
            has_more = bool(body.get("has_more", len(raw_items) == batch_limit))
        else:
            raise ConnectorConfigError(message="Phản hồi REST API phải là JSON object hoặc list.")

        records = []
        for idx, item in enumerate(raw_items[:batch_limit]):
            item_dict = item if isinstance(item, dict) else {"value": item}
            ext_id = str(item_dict.get(parsed.id_field) or f"p{page}-{idx}")
            records.append(
                build_record(
                    tenant_id=parsed.tenant_id,
                    workspace_id=parsed.workspace_id,
                    connection_id=parsed.connection_id,
                    source_id=parsed.source_id,
                    external_id=ext_id,
                    event_type=parsed.event_type,
                    payload=coerce_json_dict(item_dict),
                    metadata={"page": page},
                )
            )

        return ReadBatchResult(
            records=records,
            next_cursor=CursorState(values={"page": page + 1}),
            has_more=has_more,
        )
