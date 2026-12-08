# Thiết Kế Hệ Thống Connector & Connection

> **Trạng thái:** Đã triển khai và kiểm chứng đầy đủ tại **Phase 2** (`uip-plugin-sdk` & `uip-plugin-builtin-core`).

## 1. Tách biệt `ConnectorDefinition`, `Connection` và `ConnectorInstance`

UIP tách rõ 3 lớp thực thể để tránh trùng lặp thông tin xác thực và bảo đảm tái sử dụng an toàn giữa nhiều Pipeline:

| Thực thể | Phạm vi | Đường dẫn API | Dữ liệu chứa |
|---|---|---|---|
| `ConnectorDefinition` | Platform (từ Plugin) | `/api/v1/connectors` | Metadata kỹ thuật chỉ đọc: `connector_id`, `direction`, `capabilities`, JSON Schema cấu hình, `supported_engines`. |
| `Connection` | `Workspace` | `/api/v1/connections` | Cấu hình kết nối tái sử dụng (`endpoint_config`) + danh sách tham chiếu `SecretReference` (`secret_ref_ids`), trạng thái sức khỏe. |
| `ConnectorInstance` | `PipelineDefinition` | Thuộc Pipeline / Instances | Tham chiếu `ConnectorDefinition` + tùy chọn `Connection`, cùng tham số đọc/ghi riêng (`config`) cho bước cụ thể trong Pipeline. |

---

## 2. Đăng ký, Xác thực Cấu hình & Kiểm tra Kết nối

1. **Xác thực cấu hình (`BaseSourceConnector` / `BaseSinkConnector`):**
   - Dùng Pydantic v2 (`extra="forbid"`) qua `validate_pydantic_config()`.
   - Tích hợp sẵn lớp bảo vệ dùng chung trong `uip_plugin_sdk.security`:
     - `validate_safe_path(file_path, base_dir)`: chặn Path Traversal (`PATH_TRAVERSAL_DENIED`).
     - `validate_safe_url(url, allow_private_network=...)`: chặn SSRF tới loopback, link-local, RFC1918 và tên miền nội bộ (`SSRF_URL_BLOCKED`).
2. **Kiểm tra Kết nối (`verify_connection` & `PluginRegistry.check_connection_health`):**
   - Trong môi trường sản xuất (Phase 5), Control Plane tạo *Ephemeral Diagnostic Task* đẩy sang Data Plane để chạy `check_connection_health` bên ngoài tiến trình API.
   - `PluginRegistry` kiểm tra bắt buộc `PluginVersion.state == PluginState.ENABLED` trước khi khởi tạo bất kỳ `SourceConnector` hoặc `SinkConnector` nào.

---

## 3. Bộ 7 Connector Khởi đầu (`plugins/uip-plugin-builtin-core`)

| `connector_id` | Hướng | Năng lực khai báo (`capabilities`) | Bảo vệ an toàn |
|---|---|---|---|
| `csv-source` | `SOURCE` | `BATCH_READ`, `PAGINATION`, `INCREMENTAL_SYNC`, `CONNECTION_TEST` | `validate_safe_path` |
| `json-source` | `SOURCE` | `BATCH_READ`, `PAGINATION`, `INCREMENTAL_SYNC`, `CONNECTION_TEST` | `validate_safe_path` |
| `rest-api-source` | `SOURCE` | `BATCH_READ`, `PAGINATION`, `INCREMENTAL_SYNC`, `CONNECTION_TEST` | `validate_safe_url`, `secrets` |
| `sql-source` | `SOURCE` | `BATCH_READ`, `PAGINATION`, `INCREMENTAL_SYNC`, `CONNECTION_TEST` | `validate_safe_path`, SQL identifier whitelist + `?` params |
| `jsonl-sink` | `SINK` | `BATCH_WRITE`, `CONNECTION_TEST`, `IDEMPOTENT_DELIVERY` | `validate_safe_path`, tệp chỉ mục idempotency |
| `webhook-sink` | `SINK` | `BATCH_WRITE`, `CONNECTION_TEST`, `IDEMPOTENT_DELIVERY` | `validate_safe_url`, `Idempotency-Key` header |
| `sql-sink` | `SINK` | `BATCH_WRITE`, `CONNECTION_TEST`, `IDEMPOTENT_DELIVERY` | `validate_safe_path`, SQL identifier whitelist + bảng `_uip_sink_idempotency` |
