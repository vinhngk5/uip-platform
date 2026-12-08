"""Đầu nối đích gửi sự kiện HTTP POST qua `httpx` (`webhook-sink`)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import BaseModel
from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    DeliveryResult,
    IntegrationRecord,
)
from uip_plugin_sdk import BaseSinkConnector, parse_config_or_raise, validate_safe_url

from uip_plugin_builtin_core.connectors._helpers import build_auth_headers
from uip_plugin_builtin_core.schemas import WebhookSinkConfig


class WebhookSinkConnector(BaseSinkConnector):
    """Đầu nối đích gửi lô `IntegrationRecord` qua Webhook HTTP (SSRF & `Idempotency-Key`)."""

    config_model = WebhookSinkConfig

    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def capabilities(self) -> set[ConnectorCapability]:
        """Trả về tập năng lực thực sự được cài đặt của `webhook-sink`."""
        return {
            ConnectorCapability.BATCH_WRITE,
            ConnectorCapability.CONNECTION_TEST,
            ConnectorCapability.IDEMPOTENT_DELIVERY,
        }

    def _build_client(self, parsed: WebhookSinkConfig) -> httpx.Client:
        validate_safe_url(parsed.url, allow_private_network=parsed.allow_private_network)
        return httpx.Client(
            timeout=parsed.timeout_seconds,
            transport=self._transport,
            follow_redirects=False,
        )

    def verify_connection(
        self,
        config: BaseModel | dict[str, Any],
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Kiểm tra tính hợp lệ của URL, bí mật xác thực và khả năng tiếp cận endpoint."""
        parsed = parse_config_or_raise(WebhookSinkConfig, config)
        headers = build_auth_headers(
            auth_type=parsed.auth_type,
            secret_key_name=parsed.secret_key_name,
            api_key_header=parsed.api_key_header,
            secrets=secrets,
        )
        try:
            with self._build_client(parsed) as client:
                response = client.options(parsed.url, headers=headers)
        except httpx.HTTPError as exc:
            return ConnectionCheckResult(
                ok=False,
                message=f"Không thể kết nối tới Webhook endpoint: {exc}",
                error_code="WEBHOOK_CONNECTION_ERROR",
            )

        if response.status_code < 500:
            return ConnectionCheckResult(
                ok=True,
                message="Kiểm tra Webhook endpoint thành công.",
                details={"status_code": response.status_code},
            )
        return ConnectionCheckResult(
            ok=False,
            message=f"Webhook endpoint trả về lỗi máy chủ HTTP {response.status_code}.",
            error_code="WEBHOOK_SERVER_ERROR",
            details={"status_code": response.status_code},
        )

    def write(
        self,
        config: BaseModel | dict[str, Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult:
        """Gửi lô bản ghi qua HTTP POST kèm header `Idempotency-Key` nếu có."""
        parsed = parse_config_or_raise(WebhookSinkConfig, config)
        headers = build_auth_headers(
            auth_type=parsed.auth_type,
            secret_key_name=parsed.secret_key_name,
            api_key_header=parsed.api_key_header,
            secrets=secrets,
        )
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key

        payload = {
            "records": [record.model_dump(mode="json") for record in records],
            "count": len(records),
        }
        try:
            with self._build_client(parsed) as client:
                response = client.post(parsed.url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            return DeliveryResult(
                written_count=0,
                failed_count=len(records),
                errors=[f"Lỗi gửi Webhook: {exc}"],
            )

        if response.status_code in (208, 409):
            return DeliveryResult(written_count=0, skipped_count=len(records))

        if response.is_success:
            try:
                body = response.json()
                if isinstance(body, dict) and body.get("duplicate") is True:
                    return DeliveryResult(written_count=0, skipped_count=len(records))
            except ValueError:
                pass
            return DeliveryResult(written_count=len(records), skipped_count=0, failed_count=0)

        return DeliveryResult(
            written_count=0,
            failed_count=len(records),
            errors=[f"Webhook trả về mã lỗi HTTP {response.status_code}."],
        )
