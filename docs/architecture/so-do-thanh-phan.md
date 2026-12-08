# Sơ Đồ Thành Phần Hệ Thống (Component Diagram)

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0**.

## 1. Sơ đồ Thành phần Tổng thể

```mermaid
flowchart TD
    UI["Giao diện Quản trị (React + TypeScript + Vite - 100% Tiếng Việt)"] -->|REST /api/v1/*| CP["Control Plane (FastAPI Modular Monolith)"]
    SDK["Python SDK (uip-sdk)"] -->|REST /api/v1/*| CP
    OIDC["OIDC Provider / Local JWKS Dev Issuer"] -->|JWT + JWKS| CP

    CP -->|Async SQLAlchemy + RLS| PG["PostgreSQL (Metadata, RLS, Outbox, Audit)"]
    CP -->|Lưu & Đọc Wheel / Artifact| MinIO["MinIO / S3 Object Storage"]
    CP -->|Lấy SecretReference| Secrets["SecretProvider (Env / Docker Secrets)"]

    PG -->|Outbox Relay| Redis["Redis (Celery Broker & Cache)"]
    Redis -->|Task Queue| Worker["Data Plane (Worker Manager & Celery Workers)"]

    Worker -->|Cập nhật trạng thái Job & Attempt| PG
    Worker -->|Chẩn đoán & Khởi chạy| RM["RuntimeManager (Docker Allowlist & Digest)"]
    Worker -->|Giải mã Secret khi chạy| Secrets

    RM -->|Khởi chạy cô lập| ObseiRT["Isolated Obsei 1.x Runtime (Non-root Container)"]
    RM -->|Mở rộng đa engine| FutureRT["Future Engine Runtime (Ví dụ: Mock / Custom Engine)"]
    RM -->|Kéo Image đã duyệt| OCI["OCI Container Registry"]

    ObseiRT -->|Đọc/Ghi Single-Writer| DuckDB["Encrypted DuckDB (Thư mục & OBSEI_DB_KEY riêng)"]
    ObseiRT -->|Chạy Connector qua Bridge| ExtSys["Hệ thống Nguồn & Đích Bên ngoài"]
    ObseiRT -->|Đẩy Payload lớn| MinIO

    CP -->|Metrics & Traces| Obs["Prometheus & OpenTelemetry Collector"]
    Worker -->|Metrics & Traces| Obs
```

---

## 2. Mô tả Chi tiết Từng Thành phần & Hợp đồng Giao tiếp

| Thành phần | Công nghệ / Gói | Giao diện Giao tiếp | Ràng buộc Bảo mật & Cô lập |
|---|---|---|---|
| **Admin Web UI** | `frontend/` (React, TS, Vite) | Gọi HTTP REST `/api/v1/*` kèm Bearer JWT | Chỉ giao tiếp qua Control Plane; không chứa khóa bí mật; 100% Tiếng Việt. |
| **Python SDK** | `packages/uip-sdk` (`httpx`, `pydantic`) | Gọi HTTP REST `/api/v1/*` bằng API Key hoặc JWT | Không import ORM của Control Plane hay `uip-engine-obsei`. |
| **Control Plane** | `services/control-plane` (FastAPI) | Cung cấp REST API + OpenAPI; ghi PostgreSQL & Outbox | Kết nối PG bằng tài khoản **non-superuser**; **cấm** mount Docker socket hay import plugin/Obsei. |
| **PostgreSQL (RLS + Outbox)** | PostgreSQL 16+ | SQLAlchemy 2.x Async (`psycopg` / `asyncpg`) | Bật `ENABLE` và `FORCE ROW LEVEL SECURITY`; biến phiên `app.current_tenant_id` theo giao dịch. |
| **Outbox Relay & Broker** | `services/data-plane` + Redis + Celery | Đọc `outbox_events` -> đẩy Celery task vào Redis | Đảm bảo gửi ít nhất một lần; Worker xử lý trùng lặp qua idempotency check. |
| **Data Plane Worker** | `services/data-plane` | Thực thi Celery task (`pipeline_jobs`, `diagnostics`) | Truyền cấu hình runtime + secret đã giải mã có thời hạn cho Runtime; không để lộ secret vào log. |
| **RuntimeManager** | `services/data-plane` | Docker SDK (chỉ thành phần này dùng Docker socket) | Kiểm tra allowlist image + SHA-256 digest; chạy container non-root, `read_only`, giới hạn CPU/RAM. |
| **Isolated Obsei Runtime** | `uip-obsei-runtime` + `uip-engine-obsei` | Nhận cấu hình đầu vào + `OBSEI_DB_KEY`; xuất JSONL/Logs | **Không** có thông tin đăng nhập PostgreSQL Control Plane; mỗi phiên chạy dùng 1 tệp DuckDB riêng. |
| **MinIO / S3 & OCI Registry** | MinIO (S3 API) + Docker Registry | S3 API (wheel, artifact lớn) & OCI pull (image) | Kiểm tra SHA-256 artifact trước khi cho phép đưa plugin vào runtime image. |
| **SecretProvider** | Env / Docker Secrets (`secrets` module) | Giao diện đọc bí mật theo `SecretReference` | Chỉ giải mã tại thời điểm cần thiết ở Data Plane; Control Plane chỉ quản lý metadata tham chiếu. |
