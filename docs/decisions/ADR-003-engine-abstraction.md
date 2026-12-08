# ADR-003: Trừu Tượng Hóa Execution Engine & Tích Hợp Obsei 1.x

- **Trạng thái:** Đã chấp nhận (Đã kiểm chứng trực tiếp với `obsei==1.1.1` tại **Phase 0**)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

UIP sử dụng **Obsei 1.x (`>=1.1.0,<2.0.0`)** làm bộ máy thực thi sản xuất đầu tiên để tận dụng khả năng thu thập, ẩn danh hóa PII (`privacy.redact`, `pseudonymize`), phân loại/làm giàu (`classify`, `filter`), định tuyến (`Router`) và lưu trữ Encrypted DuckDB. Tuy nhiên, đặc tả Level 3 yêu cầu nền tảng phải hỗ trợ nhiều execution engine và **không** được để mô hình dữ liệu hay API nội bộ của Obsei rò rỉ vào `uip-core` hay hợp đồng phát triển plugin.

## 2. Quyết định

1. **Định nghĩa `EngineAdapter` trong `uip-core`:** Mọi engine phải đi qua hợp đồng chuẩn (`validate_definition`, `deploy`, `submit_execution`, `get_execution_status`, `cancel_execution`, `health_check`) kết hợp cơ chế *Capability Negotiation* và Ma trận Tương thích.
2. **Tách riêng `packages/uip-engine-obsei`:** Toàn bộ phụ thuộc vào `obsei>=1.1.0,<2.0.0` và `duckdb` nằm gọn trong gói adapter này. `ObseiEngineAdapter` dịch `PipelineDefinition` sang `obsei.config.ObseiConfig` (`obsei.yaml`), ánh xạ hai chiều `IntegrationRecord <-> obsei.core.record.Record`, và bọc UIP connectors qua cầu nối `obsei.core.protocols.Source` / `Sink`.
3. **Không sửa mã nguồn Obsei & không viết lại bộ máy Obsei:** Tái sử dụng nguyên vẹn `obsei.runner`, `obsei.pipeline`, `obsei.privacy` và `obsei.store.duckdb_store.Store` thông qua API công khai đã kiểm chứng trên `obsei==1.1.1`.
4. **Cài đặt song song `MockEngineAdapter`:** Đáp ứng cùng hợp đồng `EngineAdapter` để chứng minh tính trung lập của Core và chạy kiểm thử nhanh, xác định trong CI.

## 3. Bằng chứng Kiểm chứng Gói Thực tế (`obsei==1.1.1`)

- Đã cài đặt thành công `obsei==1.1.1` và `duckdb==1.5.6` qua `uv`.
- Xác nhận Obsei 1.x dùng cấu hình `ObseiConfig` (`version: 1`, `store`, `privacy`, `egress`, `llms`, `plugins`, `pipelines`, `alerts`), dữ liệu chuẩn `obsei.core.record.Record`, và biến môi trường `OBSEI_DB_KEY`, `OBSEI_PSEUDONYM_SALT`, `OBSEI_EGRESS_MODE`, `OBSEI_EGRESS_ALLOW`, `OBSEI_DUCKDB_EXTENSIONS`.
- Xác nhận Obsei 1.x sử dụng entry-point group `"obsei.plugins"` riêng (`Registry.load_entry_points`), tách biệt với `"uip.plugins"` của UIP.

## 4. Phương án Đã Cân nhắc

- **Dùng trực tiếp `obsei.core.record.Record` làm kiểu dữ liệu chuẩn của `uip-core`:** Bị loại vì buộc `uip-core` phải phụ thuộc `obsei` và `duckdb`, vi phạm nguyên tắc kiến trúc bất biến và khóa chặt nền tảng vào một engine duy nhất.

## 5. Hệ quả & Đánh đổi

- **Ưu điểm:** `uip-core` và các plugin connector hoàn toàn độc lập với Obsei; có thể thay thế hoặc thêm engine mới ở Phase sau mà không sửa Core.
- **Đánh đổi:** Cần duy trì lớp ánh xạ (`RecordMapper` và `ConnectorBridge`) trong `uip-engine-obsei` và giữ nó đồng bộ với `obsei>=1.1.0,<2.0.0`.
