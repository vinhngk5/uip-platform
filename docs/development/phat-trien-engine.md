# Hướng Dẫn Tích Hợp Execution Engine Mới

> **Trạng thái:** Đã hoàn thiện hướng dẫn thực hành theo chuẩn **Phase 3**.

## 1. Triển khai `EngineAdapter`

Để tích hợp một Execution Engine mới vào UIP mà **không sửa `uip-core`** hay các plugin connector hiện có:

1. Tạo một gói mới trong `packages/uip-engine-<ten>/` chỉ phụ thuộc `uip-core` và thư viện của engine mới.
2. Triển khai đầy đủ hợp đồng `uip_core.contracts.EngineAdapter`:
   - `engine_type`: chuỗi định danh duy nhất (ví dụ `"mock"`, `"spark"`).
   - `capabilities()`: trả về tập `EngineCapability` thực sự hỗ trợ.
   - `validate_definition(pipeline)`: kiểm tra cấu trúc định nghĩa pipeline có biên dịch được cho engine này không.
   - `deploy(pipeline, runtime_context)`: sinh cấu hình triển khai sạch (không ghi secret thô) vào `runtime_context.execution_dir`.
   - `submit_execution(job_id, pipeline, runtime_context)`: thực thi pipeline trong thư mục cô lập của `runtime_context`.
   - `get_execution_status(execution_id)`, `cancel_execution(execution_id)`, `health_check()`.
3. Đăng ký adapter vào `EngineRegistry` và dùng `CompatibilityMatrix` để kiểm tra `require_engine_compatibility()` trước khi chạy.

---

## 2. Tham khảo từ `ObseiEngineAdapter` & `MockEngineAdapter`

- **Ánh xạ dữ liệu không mất mát (`uip_engine_obsei.mappers`):** Bảo toàn payload, `metadata`, `trace_id`, `connection_id` của `IntegrationRecord` khi chuyển đổi sang mô hình nội bộ của engine và ngược lại.
- **Cô lập lưu trữ cục bộ (Single-Writer):** Mọi tệp trạng thái hoặc cơ sở dữ liệu cục bộ của engine (như Encrypted DuckDB của Obsei) phải nằm riêng trong `runtime_context.execution_dir` kèm khóa giải mã lấy từ `SecretProvider` / `runtime_context.environment`.
- **Cầu nối Connector (`uip_engine_obsei.bridge`):** Bọc `SourceConnector` và `SinkConnector` thông qua `ConnectorResolver` thay vì buộc gói engine phụ thuộc trực tiếp vào từng gói plugin.
- **Kiểm chứng ranh giới:** Mở rộng `tests/architecture/test_engine_boundaries.py` để chứng minh gói engine mới không import Control Plane hay Data Plane và `uip-core` không import ngược lại gói engine.
