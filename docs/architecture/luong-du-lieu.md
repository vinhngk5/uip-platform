# Luồng Dữ Liệu & Trình Tự Thực Thi (Data Flow & Sequence)

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0**.

## 1. Luồng Chẩn đoán Kết nối (`verify_connection`)

Để bảo vệ tiến trình Control Plane công khai, thao tác kiểm tra kết nối hoặc khám phá schema **không bao giờ** chạy trực tiếp trong API server. Thay vào đó, Control Plane tạo một *Ephemeral Diagnostic Task* với timeout ngắn qua Data Plane:

```mermaid
sequenceDiagram
    participant UI as Người dùng / Admin UI
    participant CP as Control Plane (FastAPI)
    participant PG as PostgreSQL (RLS + Outbox)
    participant Redis as Redis / Celery
    participant Diag as Data Plane (Ephemeral Runner)
    participant Ext as Hệ thống Nguồn / Đích

    UI->>CP: POST /api/v1/connections/{id}/verify
    CP->>CP: Xác thực JWT, RBAC & Tenant Scope
    CP->>PG: Đọc Connection + SecretReference (áp dụng RLS)
    CP->>CP: Kiểm tra cấu hình Pydantic & chính sách chống SSRF
    CP->>PG: Tạo DiagnosticTask + OutboxEvent (cùng Transaction)
    CP-->>UI: 202 Accepted (trả về diagnostic_task_id)

    PG->>Redis: Outbox Relay đẩy tác vụ lên hàng đợi ưu tiên cao
    Redis->>Diag: Celery Worker nhận tác vụ (timeout 15-30s)
    Diag->>Diag: Giải mã Secret qua SecretProvider & dựng Connector cô lập
    Diag->>Ext: Gọi verify_connection() của Connector
    Ext-->>Diag: Kết quả thành công / lỗi kết nối
    Diag->>PG: Cập nhật kết quả ConnectionCheckResult (không chứa secret)
    UI->>CP: GET /api/v1/diagnostics/{diagnostic_task_id}
    CP-->>UI: Trả về trạng thái kết nối & thông báo Tiếng Việt
```

---

## 2. Luồng Khởi chạy Job Pipeline (Execution Sequence Diagram)

Luồng chạy pipeline sử dụng *Transactional Outbox* và gắn cứng phiên bản `pipeline_version` tại thời điểm gửi lệnh:

```mermaid
sequenceDiagram
    participant App as Ứng dụng / Admin UI
    participant CP as Control Plane (FastAPI)
    participant PG as PostgreSQL (RLS + Outbox)
    participant Relay as Outbox Relay
    participant Celery as Redis / Celery Worker
    participant RM as RuntimeManager
    participant RT as Isolated Obsei 1.x Runtime

    App->>CP: POST /api/v1/pipelines/{id}/jobs (kèm Idempotency-Key)
    CP->>CP: Kiểm tra RBAC, Quota Tenant & trạng thái Pipeline (ACTIVE)
    CP->>PG: Lưu ExecutionJob (CREATED) + OutboxEvent (cùng Transaction)
    CP-->>App: 202 Accepted (job_id, status=CREATED)

    Relay->>PG: Truy vấn OutboxEvent chưa phát hành (FOR UPDATE SKIP LOCKED)
    Relay->>Celery: Đẩy job vào hàng đợi Celery (truyền trace_id)
    Relay->>PG: Đánh dấu OutboxEvent đã phát hành & Job -> QUEUED

    Celery->>PG: Kiểm tra trạng thái Job & chuyển sang RUNNING (tạo ExecutionAttempt)
    Celery->>Celery: Giải mã SecretReference & tạo OBSEI_DB_KEY riêng cho phiên chạy
    Celery->>RM: Yêu cầu khởi chạy Runtime (kiểm tra image/digest allowlist)
    RM->>RT: Chạy container non-root với thư mục DuckDB riêng & obsei.yaml
    RT->>RT: Thực thi Source -> Obsei/Transform -> Sink (Encrypted DuckDB cô lập)
    RT-->>RM: Trả mã thoát, thống kê bản ghi & structured logs
    RM-->>Celery: Kết quả thực thi & đường dẫn artifact (nếu có)

    alt Thành công
        Celery->>PG: Cập nhật ExecutionAttempt & ExecutionJob -> SUCCEEDED
    else Lỗi tạm thời (còn lượt thử lại)
        Celery->>PG: Cập nhật ExecutionJob -> RETRYING (lên lịch backoff + jitter)
    else Lỗi vĩnh viễn hoặc hết lượt thử lại
        Celery->>PG: Cập nhật ExecutionJob -> FAILED & đẩy thông tin vào DLQ
    end
```

---

## 3. Luồng Chuyển đổi & Định tuyến Dữ liệu (`IntegrationRecord`)

Mọi dữ liệu đi qua các đầu nối UIP đều được chuẩn hóa thành `IntegrationRecord` nhằm đảm bảo tính trung lập với Execution Engine và bảo toàn dữ liệu gốc:

```mermaid
flowchart LR
    Src["Hệ thống Nguồn (API / CSV / JSONL / SQL)"] -->|"SourceConnector.read()"| Rec["IntegrationRecord Chuẩn hóa (payload + metadata + trace_id)"]
    Rec -->|"Payload lớn vượt ngưỡng"| MinIO["MinIO / S3 (gắn artifact_ref)"]
    Rec -->|"Adapter Ánh xạ"| Engine["Execution Engine (Obsei 1.x Bridge / Mock)"]
    Engine -->|"PII Redaction / Transform / Lọc"| Router["Bộ Định tuyến Đa Đích (Multi-Sink Router)"]
    Router -->|"Nhánh 1"| SinkA["SinkConnector A (JSONL / Storage)"]
    Router -->|"Nhánh 2"| SinkB["SinkConnector B (Webhook / SQL)"]
    Router -->|"Bản ghi lỗi chuẩn hóa"| DLQ["Nhật ký Bản ghi Lỗi (Dead-Letter / Audit)"]
```
