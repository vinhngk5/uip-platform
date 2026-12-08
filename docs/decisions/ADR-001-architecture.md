# ADR-001: Kiến Trúc Modular Monolith Control Plane + Data Plane Độc Lập

- **Trạng thái:** Đã chấp nhận (Phase 0)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Universal Integration Platform (UIP) là nền tảng tích hợp cấp độ sản xuất (Level 3), cần đồng thời đạt được:
- Tốc độ phát triển nhanh và giao dịch nhất quán cho quản trị người thuê, plugin, kết nối, pipeline và kiểm toán.
- Khả năng mở rộng ngang, chịu lỗi và cô lập hoàn toàn khi thực thi các tác vụ đọc/ghi dữ liệu dài hạn hoặc chạy mã plugin bên thứ ba.
- Tránh bẫy phân mảnh sớm thành hàng chục microservice gây chi phí vận hành và gỡ lỗi khổng lồ khi chưa có nhu cầu tách rời vật lý cho từng domain nhỏ.

## 2. Quyết định

Áp dụng kiến trúc hai mặt phẳng tách biệt (**Dual-Plane Architecture**):
1. **Control Plane (`services/control-plane`):** Thiết kế theo mô hình **Modular Monolith** bằng FastAPI + Pydantic v2 + SQLAlchemy 2.x (async) + PostgreSQL (RLS), chia sạch sẽ thành 12 module nghiệp vụ (`identity`, `tenants`, `workspaces`, `plugins`, `connectors`, `connections`, `pipelines`, `engines`, `runtimes`, `jobs`, `secrets`, `audit`) với phân tầng `API -> Application -> Domain -> Infrastructure`.
2. **Data Plane (`services/data-plane`):** Tách thành tiến trình/dịch vụ triển khai độc lập gồm Outbox Relay, Celery Workers, `RuntimeManager` và *Ephemeral Diagnostic Runner*. Control Plane không bao giờ thực thi workload dài hoặc import trực tiếp mã plugin/Obsei.

## 3. Phương án Đã Cân nhắc

- **Phương án A (Monolith thuần nhất):** Gộp cả FastAPI và chạy connector/Obsei trong cùng tiến trình hoặc background thread. Bị loại vì lỗi hoặc OOM từ plugin/DuckDB có thể làm sập toàn bộ API quản trị và vi phạm cách ly bảo mật.
- **Phương án B (Microservices cho toàn bộ 12 module):** Mỗi module (tenants, plugins, pipelines, audit...) là một dịch vụ riêng. Bị loại vì quá phức tạp ở giai đoạn đầu (Non-goals), tăng độ trễ liên dịch vụ và khó bảo toàn giao dịch RLS + Outbox.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Giữ giao dịch ACID giữa nghiệp vụ và `outbox_events` trong PostgreSQL; ranh giới module rõ ràng cho phép tách riêng từng module (ví dụ `audit` hoặc `jobs`) thành dịch vụ độc lập trong tương lai mà không phải viết lại miền lõi.
- **Đánh đổi:** Phải duy trì kỷ luật ranh giới import giữa các module trong `control-plane` (được giám sát bằng Architecture Tests) và có thêm độ trễ ngắn khi đẩy tác vụ từ Control Plane sang Data Plane.
