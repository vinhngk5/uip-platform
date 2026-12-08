# ADR-008: Tổ Chức `uv` Workspace Monorepo & Ngoại Lệ Phụ Thuộc Của `uip-core`

- **Trạng thái:** Đã chấp nhận (Phase 0, kiểm chứng tiếp bằng Architecture Tests tại Phase 1)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Nếu đặt toàn bộ mã nguồn Control Plane, Data Plane, SDK, Obsei Adapter và Core Domain trong một tệp `pyproject.toml` chung, các lập trình viên hoặc công cụ tự động có thể vô tình import FastAPI, SQLAlchemy hoặc Obsei trực tiếp vào tầng miền lõi (`uip-core`). Mặt khác, `uip-core` cần định nghĩa các hợp đồng dữ liệu có kiểm tra kiểu mạnh (`IntegrationRecord`, `PluginManifest`, schema cấu hình) bằng Pydantic v2 thay vì viết lại bộ validator thủ công trên dict thuần.

## 2. Quyết định

1. **Tổ chức `uv` Workspace Monorepo:** Chia tách vật lý thành các gói thành viên có `pyproject.toml` riêng:
   - `packages/uip-core`
   - `packages/uip-plugin-sdk`
   - `packages/uip-engine-obsei`
   - `packages/uip-sdk`
   - `services/control-plane`
   - `services/data-plane`
   - `plugins/uip-plugin-builtin-core`
2. **Ngoại lệ phụ thuộc duy nhất của `uip-core`:** Cho phép `uip-core` phụ thuộc **duy nhất Python 3.11+ Standard Library và `pydantic>=2.0`**. Cấm tuyệt đối mọi thư viện web, ORM, queue, container hoặc execution engine.
3. **Bảo vệ tự động:** Thiết lập Architecture Tests (phân tích AST / import graph) chạy trong CI để thất bại ngay nếu phát hiện import vi phạm ranh giới.

## 3. Phương án Đã Cân nhắc

- **Giữ `uip-core` hoàn toàn không có thư viện ngoài (chỉ `dataclasses`):** Bị loại vì mọi schema trong `PluginManifest`, `ConnectorDefinition` và API DTO đều cần Pydantic v2 validation & JSON Schema export; viết lại validator thủ công sẽ trùng lặp và dễ lỗi.
- **Tách mỗi gói thành các Git repository riêng biệt (Multi-repo):** Bị loại vì làm chậm quá trình phát triển tích hợp giữa các Phase, khó chạy kiểm thử hợp đồng và tích hợp xuyên suốt trên cùng một PR.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Ranh giới kiến trúc được ép buộc ngay ở cấp độ đóng gói và khóa `uv.lock`; mỗi image Docker chỉ cài đúng các gói workspace mà nó cần (ví dụ `uip-control-plane` không cài `obsei` hay `docker`).
- **Đánh đổi:** Cấu trúc `pyproject.toml` ban đầu cần khai báo cẩn thận hơn và yêu cầu đồng bộ phiên bản nội bộ trong workspace.
