"""Kiểm thử toàn bộ 7 đầu nối khởi đầu bằng `ConnectorContractTestSuite`."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from uip_core import IntegrationRecord, SinkConnector, SourceConnector
from uip_plugin_builtin_core.connectors import (
    CsvSourceConnector,
    JsonlSinkConnector,
    JsonSourceConnector,
    RestApiSourceConnector,
    SqlSinkConnector,
    SqlSourceConnector,
    WebhookSinkConnector,
)
from uip_plugin_sdk import SinkContractTestSuite, SourceContractTestSuite


def _sample_records() -> list[IntegrationRecord]:
    """Tạo danh sách `IntegrationRecord` mẫu phục vụ các bộ Sink contract test."""
    now = datetime.now(UTC)
    return [
        IntegrationRecord(
            tenant_id="tnt_test",
            workspace_id="wsp_test",
            connection_id="cnn_test",
            source_id="cin_test",
            external_id="ext-1",
            event_type="feedback.created",
            event_time=now,
            payload={"text": "Hài lòng", "score": 5},
        ),
        IntegrationRecord(
            tenant_id="tnt_test",
            workspace_id="wsp_test",
            connection_id="cnn_test",
            source_id="cin_test",
            external_id="ext-2",
            event_type="feedback.created",
            event_time=now,
            payload={"text": "Bình thường", "score": 3},
        ),
    ]


class TestCsvSourceContract(SourceContractTestSuite):
    """Kiểm chứng hợp đồng cho `CsvSourceConnector`."""

    def create_connector(self) -> SourceConnector:
        return CsvSourceConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        csv_path = tmp_path / "input.csv"
        csv_path.write_text("id,msg\n1,Xin chào\n2,Tạm biệt\n", encoding="utf-8")
        return {"base_dir": str(tmp_path), "file_path": "input.csv", "id_column": "id"}

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "../../etc/passwd"}


class TestJsonSourceContract(SourceContractTestSuite):
    """Kiểm chứng hợp đồng cho `JsonSourceConnector`."""

    def create_connector(self) -> SourceConnector:
        return JsonSourceConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        json_path = tmp_path / "items.jsonl"
        rows = [{"id": "j1", "text": "Dòng 1"}, {"id": "j2", "text": "Dòng 2"}]
        json_path.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in rows) + "\n",
            encoding="utf-8",
        )
        return {"base_dir": str(tmp_path), "file_path": "items.jsonl"}

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "../secret.jsonl"}


class TestRestApiSourceContract(SourceContractTestSuite):
    """Kiểm chứng hợp đồng cho `RestApiSourceConnector` qua `httpx.MockTransport`."""

    def create_connector(self) -> SourceConnector:
        def _handler(request: httpx.Request) -> httpx.Response:
            assert request.headers.get("Authorization") == "Bearer token-123"
            page = int(request.url.params.get("page", "1"))
            limit = int(request.url.params.get("limit", "50"))
            all_items = [{"id": "r1", "text": "A"}, {"id": "r2", "text": "B"}]
            start = (page - 1) * limit
            chunk = all_items[start : start + limit]
            return httpx.Response(200, json={"items": chunk, "has_more": start + limit < 2})

        return RestApiSourceConnector(transport=httpx.MockTransport(_handler))

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {
            "base_url": "https://api.example.com",
            "endpoint_path": "/v1/feedback",
            "auth_type": "bearer",
            "secret_key_name": "api_token",
        }

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_url": "http://169.254.169.254/latest/meta-data/"}

    def valid_secrets(self) -> dict[str, str] | None:
        return {"api_token": "token-123"}


class TestSqlSourceContract(SourceContractTestSuite):
    """Kiểm chứng hợp đồng cho `SqlSourceConnector` với SQLite tham số hóa."""

    def create_connector(self) -> SourceConnector:
        return SqlSourceConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        db_file = tmp_path / "source.db"
        with sqlite3.connect(db_file) as conn:
            conn.execute("CREATE TABLE feedback (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
            conn.execute("INSERT INTO feedback (id, body) VALUES (1, 'Một'), (2, 'Hai')")
        return {
            "base_dir": str(tmp_path),
            "db_path": "source.db",
            "table_name": "feedback",
            "cursor_column": "id",
            "id_column": "id",
        }

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {
            "base_dir": str(tmp_path),
            "db_path": "source.db",
            "table_name": "feedback; DROP TABLE users;--",
        }


class TestJsonlSinkContract(SinkContractTestSuite):
    """Kiểm chứng hợp đồng cho `JsonlSinkConnector`."""

    def create_connector(self) -> SinkConnector:
        return JsonlSinkConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "out/records.jsonl"}

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "../../outside.jsonl"}

    def sample_records(self) -> Sequence[IntegrationRecord]:
        return _sample_records()


class TestWebhookSinkContract(SinkContractTestSuite):
    """Kiểm chứng hợp đồng cho `WebhookSinkConnector` qua `httpx.MockTransport`."""

    def create_connector(self) -> SinkConnector:
        seen_idem_keys: set[str] = set()

        def _handler(request: httpx.Request) -> httpx.Response:
            if request.method == "OPTIONS":
                return httpx.Response(204)
            assert request.headers.get("X-Webhook-Token") == "wh-secret"
            idem = request.headers.get("Idempotency-Key")
            if idem and idem in seen_idem_keys:
                return httpx.Response(200, json={"duplicate": True})
            if idem:
                seen_idem_keys.add(idem)
            return httpx.Response(202, json={"accepted": True})

        return WebhookSinkConnector(transport=httpx.MockTransport(_handler))

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {
            "url": "https://hooks.example.com/ingest",
            "auth_type": "api_key",
            "secret_key_name": "webhook_secret",
        }

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"url": "http://127.0.0.1:9000/internal-hook"}

    def sample_records(self) -> Sequence[IntegrationRecord]:
        return _sample_records()

    def valid_secrets(self) -> dict[str, str] | None:
        return {"webhook_secret": "wh-secret"}


class TestSqlSinkContract(SinkContractTestSuite):
    """Kiểm chứng hợp đồng cho `SqlSinkConnector` với SQLite và chống ghi trùng."""

    def create_connector(self) -> SinkConnector:
        return SqlSinkConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {
            "base_dir": str(tmp_path),
            "db_path": "sink.db",
            "table_name": "ingested_records",
        }

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {
            "base_dir": str(tmp_path),
            "db_path": "../escape.db",
            "table_name": "bad-name!",
        }

    def sample_records(self) -> Sequence[IntegrationRecord]:
        return _sample_records()
