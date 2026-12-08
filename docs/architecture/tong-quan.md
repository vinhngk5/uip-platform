# Tổng Quan Nền Tảng Tích Hợp Toàn Diện (UIP)

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0**.

## 1. Mục tiêu và Phạm vi Nền tảng (Level 3)

**Universal Integration Platform (UIP)** là nền tảng tích hợp dữ liệu hướng sản xuất (Level 3 Integration Platform), được thiết kế để kết nối đồng nhất giữa các hệ thống nguồn/đích (APIs, tệp tin, cơ sở dữ liệu, hệ thống nhắn tin, webhooks, dịch vụ AI, kho lưu trữ) với các bộ máy xử lý dữ liệu có thể thay thế (khởi đầu với **Obsei 1.x**).

### 1.1. 18 Năng lực Cốt lõi

1. Giao diện phát triển đầu nối thống nhất (`SourceConnector`, `SinkConnector`) theo chuẩn hợp đồng đồng bộ.
2. Đăng ký độc lập các đầu nối đầu vào và đầu ra thông qua bản mô tả kỹ thuật (`ConnectorDefinition`).
3. Kiến trúc plugin có phiên bản (đóng gói Python wheel, entry point `uip.plugins`, vòng đời 8 trạng thái).
4. Quản lý cấu hình kết nối tập trung (`Connection` tái sử dụng theo `Workspace` và `ConnectorInstance` theo Pipeline).
5. Hỗ trợ đa bộ máy thực thi (multi-engine) qua hợp đồng trừu tượng `EngineAdapter`.
6. Tích hợp **Obsei `1.x` (`>=1.1.0,<2.0.0`)** làm bộ máy thực thi sản xuất đầu tiên.
7. Quản lý định nghĩa pipeline trung lập với engine (`PipelineDefinition`), có phiên bản và vòng đời rõ ràng.
8. Quản lý môi trường thực thi cô lập (`RuntimeManager` với danh sách cho phép image/digest Docker).
9. Điều phối tác vụ phân tán tin cậy qua *Hộp thư đi giao dịch (Transactional Outbox)*, Redis và Celery.
10. Cô lập đa người thuê (*Multi-tenancy*) từ tầng API, Service, Repository đến **PostgreSQL Row-Level Security (RLS)**.
11. Xác thực chuẩn OIDC (JWT + JWKS), API key băm an toàn và dịch vụ định danh cục bộ (`Local JWKS Dev Issuer`).
12. Phân quyền theo vai trò (**RBAC**) gắn phạm vi Tenant/Workspace.
13. Quản lý cấu hình tập trung tách biệt khỏi thông tin nhạy cảm qua `SecretProvider` và `SecretReference`.
14. Khả năng quan sát toàn diện (Structured JSON Logs, Prometheus metrics, OpenTelemetry tracing, Audit Logs).
15. Đóng gói và triển khai tiêu chuẩn bằng Docker và Docker Compose (hardening non-root, giới hạn tài nguyên).
16. Cung cấp REST API chuẩn hóa theo phiên bản (`/api/v1/...`) kèm mã lỗi song ngữ `{error_code, message}`.
17. Cung cấp thư viện khách hàng Python độc lập (`uip-sdk`).
18. Cung cấp giao diện quản trị web (`frontend/` React + TypeScript + Vite) **100% Tiếng Việt**.

### 1.2. Phạm vi Ngoài Mục tiêu (Non-goals)

Để tránh thiết kế quá mức hoặc phân mảnh sớm, UIP **không** thực hiện:

- Không viết lại bộ máy xử lý nội bộ của Obsei hoặc sao chép các tính năng phân tích/PII mà Obsei đã cung cấp.
- Không xây dựng một workflow engine đa dụng cạnh tranh với Airflow/Temporal.
- Không xây dựng sàn giao dịch plugin công khai (public marketplace) ở giai đoạn đầu.
- Không tự động thực thi các gói Python tùy ý do người dùng tải lên trực tiếp trong Control Plane.
- Không tách mỗi module nghiệp vụ thành một microservice riêng lẻ; sử dụng *Modular Monolith* cho Control Plane.
- Không bắt buộc Kubernetes cho triển khai ban đầu (chỉ giữ interface `RuntimeManager` sạch để mở rộng sau).
- Không cài đặt mọi loại connector có thể trước khi kiểm chứng kiến trúc lõi.
- Không đưa Kafka hoặc hạ tầng nặng vào khi Redis + Transactional Outbox đã đáp ứng tốt.

---

## 2. Bối cảnh Hệ thống (System Context Diagram)

```mermaid
flowchart LR
    Admin["Quản trị viên / Người vận hành"] -->|"Web Console (100% Tiếng Việt)"| UIP["Universal Integration Platform (UIP)"]
    ExtApp["Ứng dụng Bên ngoài"] -->|"REST API / Python SDK (uip-sdk)"| UIP
    IdP["Nhà cung cấp Định danh (OIDC / Local JWKS)"] -->|"Xác thực JWT / JWKS"| UIP
    UIP -->|"Thu thập dữ liệu (Source Connectors)"| Sources["Hệ thống Nguồn (REST API, CSV/JSONL, SQL, Webhook)"]
    UIP -->|"Phân phối dữ liệu (Sink Connectors)"| Sinks["Hệ thống Đích (JSONL, Webhook, SQL, Storage)"]
    UIP -->|"Lưu trữ Artifact & Wheel"| ObjectStore["Kho Đối tượng (MinIO / S3)"]
    UIP -->|"Đọc Khóa Bí mật"| Secrets["Kho Bí mật (Env / Docker Secrets / Vault)"]
    UIP -->|"Xuất Metrics & Traces"| Obs["Giám sát (Prometheus & OpenTelemetry)"]
```

---

## 3. Các Nguyên tắc Kiến trúc Cốt lõi

1. **Đảo ngược Phụ thuộc (Dependency Inversion):** `packages/uip-core` là lõi thuần túy, chỉ phụ thuộc Python 3.11+ stdlib và `pydantic>=2.0`. Mọi công nghệ bên ngoài (FastAPI, SQLAlchemy, Obsei, Docker, Redis, Celery) phải kết nối qua Adapter ở tầng ngoài.
2. **Tách biệt Control Plane và Data Plane:** Control Plane là *Modular Monolith* quản lý metadata, bảo mật, cấu hình và ghi *Transactional Outbox*. Control Plane **tuyệt đối không** thực thi tác vụ dài hạn hay import/chạy mã plugin/Obsei. Ngay cả `verify_connection` và `discover_schema` cũng được đẩy sang Data Plane qua *Ephemeral Diagnostic Task*.
3. **Cô lập Thực thi & Hạ tầng:** Tiến trình web công khai không được mount `/var/run/docker.sock`. Chỉ `RuntimeManager` tin cậy mới khởi chạy container theo allowlist image + SHA-256 digest, non-root, giới hạn CPU/RAM và không cấp quyền truy cập PostgreSQL của Control Plane cho runtime container.
4. **Cô lập Kho dữ liệu Obsei (Single-Writer Encrypted DuckDB):** Mỗi lần chạy runtime Obsei 1.x được cấp thư mục dữ liệu, tệp `.duckdb`, khóa `OBSEI_DB_KEY` và pseudonym salt riêng qua `SecretProvider`. Tuyệt đối không dùng chung một tệp DuckDB writable giữa các tiến trình song song.
5. **Đa người thuê Chặt chẽ (Defense-in-Depth Multi-tenancy):** Thực thi cô lập `tenant_id` đồng thời ở tầng API Authorization, Application Service, Repository và PostgreSQL Row-Level Security (RLS) với tài khoản non-superuser.
6. **Trung thực Ngôn ngữ & Hợp đồng API:** Giao diện, tài liệu, thông báo lỗi cho người dùng và docstring 100% Tiếng Việt; định danh mã nguồn, đường dẫn REST và `error_code` giữ Tiếng Anh chuẩn để ổn định SDK.
