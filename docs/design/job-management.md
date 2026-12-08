# Thiết Kế Quản Lý Job & Điều Phối Phân Tán

> **Trạng thái:** Đã triển khai và kiểm chứng tại **Phase 5** (`uip_data_plane.{outbox_relay,celery_app,worker_manager,reliability,diagnostics}`).

## 1. Vòng đời `ExecutionJob` & `ExecutionAttempt`

- Vòng đời `ExecutionJob`: `CREATED -> QUEUED -> RUNNING -> SUCCEEDED | FAILED | CANCELLED | RETRYING`.
- Mỗi lần Worker tiếp nhận chạy sẽ tạo một bản ghi `ExecutionAttempt` (`attempt_number`, `worker_id`, `runtime_id`, `records_read`, `records_written`, `exit_code`, `error_code`, `error_message`).
- Mọi trạng thái cuối cùng đều cập nhật bởi Data Plane Worker/Relay vào cơ sở dữ liệu chuẩn, bảo đảm khi Runtime container sập (exit code khác 0 hoặc timeout), Control Plane API vẫn hoạt động bình thường.

---

## 2. Mẫu Transactional Outbox & Outbox Relay

1. **Control Plane:** Trong cùng một giao dịch DB khi nhận `POST /api/v1/pipelines/{id}/jobs` hoặc `POST /api/v1/connections/{id}/verify`, ghi đồng thời `ExecutionJob`/`DiagnosticTask` và `OutboxEvent` (`PENDING`).
2. **Outbox Relay (`OutboxRelay.poll_and_dispatch_once`):**
   - Đọc các bản ghi `PENDING` (sử dụng `FOR UPDATE SKIP LOCKED` trên PostgreSQL).
   - Chuyển `ExecutionJob` từ `CREATED -> QUEUED` và đẩy tác vụ sang Celery (`pipeline_jobs` hoặc `diagnostics` ưu tiên cao).
   - Đánh dấu `OutboxEvent.status = "PUBLISHED"` tránh phát hành trùng lặp.

---

## 3. Độ tin cậy: Backoff, Jitter, Quota & Dead-Letter

- **Phân loại lỗi (`classify_failure`):**
  - `PERMANENT` (`SSRF_URL_BLOCKED`, `PATH_TRAVERSAL_DENIED`, `PLUGIN_NOT_APPROVED`, `RUNTIME_IMAGE_NOT_APPROVED`, `FORBIDDEN_RUNTIME_CREDENTIAL`, `SECRET_RESOLUTION_FAILED`, `ENGINE_CAPABILITY_MISMATCH`...): chuyển thẳng `FAILED` và ghi Dead-Letter.
  - `TRANSIENT` (timeout, lỗi mạng, sập tạm thời): thử lại nếu `retry_count < max_retries`.
- **Exponential Backoff + Jitter (`compute_backoff_delay`):** Tính `min(max_delay, base * 2^attempt) + uniform(0, 0.25 * exp)`.
- **Hạn mức Tenant (`max_concurrent_jobs`):** `WorkerManager` kiểm tra số job đang `RUNNING` của Tenant trước khi chạy; nếu vượt quá sẽ ném `TenantQuotaExceededError`.
- **Dead-Letter (`DeadLetterRecordDB` & `OutboxEvent.status = "DEAD_LETTER"`):** Lưu trữ toàn bộ thông tin lỗi và payload của job thất bại vĩnh viễn để điều tra và phát lại thủ công.
