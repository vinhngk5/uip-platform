"""Bộ kiểm thử hợp đồng dùng chung (`ConnectorContractTestSuite`) cho Source & Sink."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from uip_core import (
    ConnectionCheckResult,
    ConnectorCapability,
    IntegrationRecord,
    SinkConnector,
    SourceConnector,
    ValidationResult,
)


class SourceContractTestSuite(ABC):
    """Bộ kiểm thử hợp đồng chuẩn dành cho mọi `SourceConnector` trong UIP.

    Mục đích:
        Các gói plugin kế thừa lớp này và cung cấp fixture cho connector cụ thể
        để tự động kiểm chứng hợp đồng, kiểm tra cấu hình, kết nối và tính trung thực
        của `capabilities()` (pagination/incremental cursor).
    """

    @abstractmethod
    def create_connector(self) -> SourceConnector:
        """Khởi tạo thực thể `SourceConnector` cần kiểm thử."""

    @abstractmethod
    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        """Trả về cấu hình hợp lệ kèm dữ liệu mẫu tại `tmp_path`."""

    @abstractmethod
    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        """Trả về cấu hình sai hoặc vi phạm bảo mật (SSRF / Path Traversal)."""

    def valid_secrets(self) -> dict[str, str] | None:
        """Thông tin bí mật giả lập đi kèm khi test (mặc định None)."""
        return None

    def test_implements_source_protocol(self) -> None:
        """Xác nhận đầu nối tuân thủ giao thức `SourceConnector` của `uip-core`."""
        connector = self.create_connector()
        assert isinstance(connector, SourceConnector)

    def test_validate_config_accepts_valid_and_rejects_invalid(self, tmp_path: Path) -> None:
        """Kiểm tra `validate_config` phân biệt chính xác cấu hình hợp lệ và lỗi."""
        connector = self.create_connector()
        ok_res = connector.validate_config(self.valid_config(tmp_path))
        assert isinstance(ok_res, ValidationResult)
        assert ok_res.is_valid is True, f"Cấu hình hợp lệ bị từ chối: {ok_res.errors}"

        bad_res = connector.validate_config(self.invalid_config(tmp_path))
        assert isinstance(bad_res, ValidationResult)
        assert bad_res.is_valid is False
        assert len(bad_res.errors) >= 1

    def test_verify_connection_contract(self, tmp_path: Path) -> None:
        """Kiểm tra `verify_connection` trả về `ConnectionCheckResult` chuẩn."""
        connector = self.create_connector()
        res = connector.verify_connection(
            self.valid_config(tmp_path),
            secrets=self.valid_secrets(),
        )
        assert isinstance(res, ConnectionCheckResult)
        if ConnectorCapability.CONNECTION_TEST in connector.capabilities():
            assert res.ok is True, f"verify_connection thất bại: {res.message}"

    def test_capabilities_honest_and_resumable_read(self, tmp_path: Path) -> None:
        """Kiểm tra `capabilities()` trung thực và hỗ trợ phân trang/cursor nếu có khai báo."""
        connector = self.create_connector()
        caps = connector.capabilities()
        assert len(caps) >= 1

        cfg = self.valid_config(tmp_path)
        secrets = self.valid_secrets()
        first_batch = connector.read(cfg, cursor=None, limit=1, secrets=secrets)
        assert len(first_batch.records) <= 1

        if ConnectorCapability.PAGINATION in caps or ConnectorCapability.INCREMENTAL_SYNC in caps:
            assert first_batch.next_cursor is not None, (
                "Đầu nối khai báo PAGINATION/INCREMENTAL_SYNC nhưng không trả về next_cursor."
            )
            second_batch = connector.read(
                cfg,
                cursor=first_batch.next_cursor,
                limit=10,
                secrets=secrets,
            )
            first_ids = {rec.external_id for rec in first_batch.records}
            second_ids = {rec.external_id for rec in second_batch.records}
            assert first_ids.isdisjoint(second_ids), (
                "Đọc tiếp từ next_cursor trả về bản ghi trùng lặp với lô trước."
            )


class SinkContractTestSuite(ABC):
    """Bộ kiểm thử hợp đồng chuẩn dành cho mọi `SinkConnector` trong UIP."""

    @abstractmethod
    def create_connector(self) -> SinkConnector:
        """Khởi tạo thực thể `SinkConnector` cần kiểm thử."""

    @abstractmethod
    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        """Trả về cấu hình đầu nối đích hợp lệ tại `tmp_path`."""

    @abstractmethod
    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        """Trả về cấu hình đầu nối đích sai hoặc vi phạm bảo mật."""

    @abstractmethod
    def sample_records(self) -> Sequence[IntegrationRecord]:
        """Trả về danh sách `IntegrationRecord` mẫu để kiểm thử ghi."""

    def valid_secrets(self) -> dict[str, str] | None:
        """Thông tin bí mật giả lập đi kèm khi test (mặc định None)."""
        return None

    def test_implements_sink_protocol(self) -> None:
        """Xác nhận đầu nối tuân thủ giao thức `SinkConnector` của `uip-core`."""
        connector = self.create_connector()
        assert isinstance(connector, SinkConnector)

    def test_validate_config_accepts_valid_and_rejects_invalid(self, tmp_path: Path) -> None:
        """Kiểm tra `validate_config` phân biệt chính xác cấu hình hợp lệ và lỗi."""
        connector = self.create_connector()
        ok_res = connector.validate_config(self.valid_config(tmp_path))
        assert isinstance(ok_res, ValidationResult)
        assert ok_res.is_valid is True, f"Cấu hình hợp lệ bị từ chối: {ok_res.errors}"

        bad_res = connector.validate_config(self.invalid_config(tmp_path))
        assert isinstance(bad_res, ValidationResult)
        assert bad_res.is_valid is False
        assert len(bad_res.errors) >= 1

    def test_verify_connection_contract(self, tmp_path: Path) -> None:
        """Kiểm tra `verify_connection` trả về `ConnectionCheckResult` chuẩn."""
        connector = self.create_connector()
        res = connector.verify_connection(
            self.valid_config(tmp_path),
            secrets=self.valid_secrets(),
        )
        assert isinstance(res, ConnectionCheckResult)
        if ConnectorCapability.CONNECTION_TEST in connector.capabilities():
            assert res.ok is True, f"verify_connection thất bại: {res.message}"

    def test_write_and_idempotency_contract(self, tmp_path: Path) -> None:
        """Kiểm tra ghi dữ liệu và chống ghi trùng nếu khai báo `IDEMPOTENT_DELIVERY`."""
        connector = self.create_connector()
        caps = connector.capabilities()
        assert len(caps) >= 1

        cfg = self.valid_config(tmp_path)
        records = list(self.sample_records())
        secrets = self.valid_secrets()
        idem_key = "contract-test-idem-001"

        first = connector.write(cfg, records, idempotency_key=idem_key, secrets=secrets)
        assert first.written_count == len(records)
        assert first.failed_count == 0

        if ConnectorCapability.IDEMPOTENT_DELIVERY in caps:
            second = connector.write(cfg, records, idempotency_key=idem_key, secrets=secrets)
            assert second.written_count == 0
            assert second.skipped_count == len(records)


ConnectorContractTestSuite = (SourceContractTestSuite, SinkContractTestSuite)
