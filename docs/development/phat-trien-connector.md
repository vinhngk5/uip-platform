# Hướng Dẫn Phát Triển Connector (Source & Sink)

> **Trạng thái:** Đã hoàn thiện hướng dẫn thực hành theo chuẩn **Phase 2**.

## 1. Triển khai `SourceConnector` và `SinkConnector`

Kế thừa `BaseSourceConnector` hoặc `BaseSinkConnector` từ `uip_plugin_sdk` và sử dụng chữ ký **đồng bộ (synchronous)** theo quy định của `uip-core`:

1. **Khai báo `config_model` (Pydantic v2 `extra="forbid"`):**
   - Dùng `validate_safe_path(file_path, base_dir)` nếu đầu nối đọc/ghi tệp cục bộ.
   - Dùng `validate_safe_url(url, allow_private_network=...)` nếu đầu nối gọi HTTP ra ngoài.
   - Tuyệt đối không đặt giá trị bí mật vào schema cấu hình; đọc qua tham số `secrets: dict[str, str] | None`.
2. **Khai báo `capabilities()` trung thực:**
   - Chỉ khai báo `ConnectorCapability.PAGINATION` / `INCREMENTAL_SYNC` khi `read()` sử dụng `cursor` và trả về `next_cursor` phục hồi được không trùng lặp.
   - Chỉ khai báo `ConnectorCapability.IDEMPOTENT_DELIVERY` khi `write(..., idempotency_key=...)` chống được ghi trùng khi gọi lại với cùng khóa.
   - Chỉ khai báo `ConnectorCapability.CONNECTION_TEST` khi `verify_connection()` kiểm tra thực sự khả năng tiếp cận nguồn/đích.
3. **Thông báo Tiếng Việt:** Mọi thông báo trong `ValidationResult.errors`, `ConnectionCheckResult.message` và `ConnectorConfigError.message` phải viết bằng Tiếng Việt rõ nghĩa.

---

## 2. Kiểm thử Bằng `ConnectorContractTestSuite`

Mọi connector mới bắt buộc viết class test kế thừa `SourceContractTestSuite` hoặc `SinkContractTestSuite` từ `uip_plugin_sdk`:

```python
from pathlib import Path
from typing import Any
from uip_core import SourceConnector
from uip_plugin_sdk import SourceContractTestSuite

class TestMySourceContract(SourceContractTestSuite):
    def create_connector(self) -> SourceConnector:
        return MySourceConnector()

    def valid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "sample.csv"}

    def invalid_config(self, tmp_path: Path) -> dict[str, Any]:
        return {"base_dir": str(tmp_path), "file_path": "../../etc/passwd"}
```

Bộ test kế thừa sẽ tự động chạy các bài kiểm tra: tuân thủ `Protocol`, chấp nhận cấu hình hợp lệ / từ chối cấu hình sai hoặc vi phạm bảo mật, kiểm tra `verify_connection`, kiểm tra tính trung thực của `PAGINATION`/`INCREMENTAL_SYNC` (cursor không lặp lại) hoặc `IDEMPOTENT_DELIVERY` (gửi lại cùng `idempotency_key` có `written_count == 0`).
