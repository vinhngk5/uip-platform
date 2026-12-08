# Kiến Trúc Data Plane & Thực Thi Phân Tán

> **Trạng thái:** Đã hoàn thiện kiến trúc tại **Phase 0** và triển khai hoàn chỉnh trong `services/data-plane` tại **Phase 5**.

## 1. Vai trò của Data Plane

**Data Plane** (`services/data-plane`) là tầng thực thi độc lập, có khả năng mở rộng ngang tách biệt hoàn toàn khỏi chu kỳ yêu cầu HTTP của Control Plane. Data Plane đảm nhận toàn bộ công việc tương tác mạng/tệp với hệ thống bên ngoài, gọi adapter của Execution Engine và quản lý vòng đời container runtime.

### Các thành phần chính trong Data Plane

1. **Outbox Relay:** Tiến trình đọc các bản ghi chưa phát hành trong bảng `outbox_events` của PostgreSQL (sử dụng khóa chọn `FOR UPDATE SKIP LOCKED`), đẩy tác vụ vào Redis/Celery và đánh dấu đã phát hành để đảm bảo ngữ nghĩa *ít nhất một lần (at-least-once delivery)*.
2. **Worker Manager & Celery Workers:** Các worker tiêu thụ hàng đợi tác vụ theo loại (hàng đợi `pipeline_jobs`, hàng đợi ưu tiên cao `diagnostics`), theo dõi heartbeat, giới hạn đồng thời theo Tenant và phân loại lỗi để quyết định retry hay chuyển sang *Dead-Letter Queue (DLQ)*.
3. **RuntimeManager:** Thành phần tin cậy duy nhất được phép giao tiếp với Docker Daemon để khởi tạo, giám sát tài nguyên, thu thập logs/metrics và dừng các **Isolated Runtime Container** (`uip-obsei-runtime` hoặc engine tương lai).
4. **Ephemeral Diagnostic Runner:** Bộ thực thi ngắn hạn (timeout ngắn 15–30 giây) chuyên phục vụ các yêu cầu `verify_connection` và `discover_schema` từ Control Plane mà không cần khởi tạo cả một pipeline dài hạn.

---

## 2. Cơ chế Thực thi Cô lập

Để ngăn chặn mã nguồn plugin hoặc lỗi từ dữ liệu bên ngoài xâm phạm nền tảng:

- **Danh sách Image Cho phép (Allowlist + SHA-256 Digest):** `RuntimeManager` chỉ khởi chạy container từ các image và mã băm SHA-256 đã được đăng ký hợp lệ trong bảng `runtimes` của Control Plane. Tuyệt đối từ chối tên image trôi nổi hoặc tag `:latest` không có digest.
- **Không chia sẻ thông tin đăng nhập PostgreSQL Control Plane:** Runtime container **không bao giờ** được cấp chuỗi kết nối PostgreSQL của Control Plane. Mọi trạng thái thực thi, số lượng bản ghi và logs đều được thu thập bởi `Worker` / `RuntimeManager` thông qua giao diện chuẩn (stdout JSON logs, tệp kết quả hoặc API nội bộ của worker) rồi mới cập nhật về PostgreSQL.
- **Cô lập Container:**
  - Chạy với người dùng **non-root** (UID/GID cố định).
  - Bật `read_only: true` cho root filesystem; chỉ gắn mount thư mục dữ liệu làm việc riêng biệt và `/tmp` giới hạn kích thước.
  - Áp dụng giới hạn cứng `cpus` và `mem_limit` theo cấu hình `Runtime`.
  - Áp dụng chính sách mạng (egress network isolation) và kiểm tra chống **SSRF** trước khi mở kết nối ra ngoài.
- **Cô lập Obsei 1.x Encrypted DuckDB (Single-Writer):**
  - Mỗi phiên thực thi runtime được cấp một `runtime_data_dir` riêng (ví dụ: `/var/lib/uip/runtimes/<runtime_execution_id>/`), tệp DuckDB riêng, khóa `OBSEI_DB_KEY` và pseudonym salt riêng lấy động từ `SecretProvider`.
  - Sau khi hoàn tất tác vụ hoặc hết hạn lưu giữ, `RuntimeManager` thu hồi container và dọn dẹp/lưu trữ dữ liệu tạm theo chính sách.

---

## 3. Phục hồi Lỗi & Đảm bảo Độ tin cậy

- **Idempotency Key:** Mọi `ExecutionJob` mang khóa bất biến (idempotency key) và gắn cứng `pipeline_version` tại thời điểm gửi lệnh; Celery worker kiểm tra trạng thái hợp lệ trong PostgreSQL trước khi chạy để tránh thực thi trùng lặp khi Outbox Relay gửi lại.
- **Thử lại Thông minh (Exponential Backoff + Jitter):** Khi gặp lỗi tạm thời (mạng, rate limit từ API đích), tác vụ chuyển sang `RETRYING` với thời gian chờ tăng theo hàm mũ cộng nhiễu ngẫu nhiên (*jitter*) nhằm tránh bão kết nối (*thundering herd*).
- **Phân loại Lỗi:** Tách bạch **Lỗi tạm thời (Transient Error)** được phép thử lại và **Lỗi vĩnh viễn (Permanent Error)** (sai thông tin xác thực, cấu hình không hợp lệ, vi phạm SSRF) chuyển thẳng sang `FAILED` và ghi nhận chi tiết Tiếng Việt.
- **Giới hạn Thời gian & Hạn mức (Timeout & Tenant Quotas):** Tác vụ vượt thời gian cho phép sẽ bị `RuntimeManager` gửi tín hiệu dừng êm (graceful `SIGTERM` trước khi `SIGKILL`). Mỗi Tenant có giới hạn số job chạy đồng thời để tránh một tenant chiếm dụng toàn bộ worker.
- **Cô lập Sập Runtime:** Khi một runtime container gặp lỗi OOM hoặc crash do dữ liệu bất thường, lỗi chỉ giới hạn trong container đó; `Worker` bắt mã thoát (exit code), ghi log chuẩn JSON, cập nhật `ExecutionAttempt` thất bại mà không làm gián đoạn Control Plane hoặc các job của tenant khác.

---

## 4. Ánh xạ Triển khai `services/data-plane` (Phase 5)

| Thành phần | Module trong `uip_data_plane` | Trách nhiệm thực thi |
|---|---|---|
| `OutboxRelay` | `uip_data_plane.outbox_relay` | Quét `outbox_events` (`FOR UPDATE SKIP LOCKED` trên PG), chuyển `CREATED -> QUEUED`, gửi Celery task. |
| `create_celery_app` | `uip_data_plane.celery_app` | Ứng dụng Celery phân tách hàng đợi `pipeline_jobs` và `diagnostics`. |
| `RuntimeManager`, `DockerRuntimeBackend` | `uip_data_plane.runtime_manager` | Kiểm tra allowlist image/digest, chặn credentials DB Control Plane, container non-root/read-only/CPU+RAM. |
| `EphemeralDiagnosticRunner` | `uip_data_plane.diagnostics` | Chạy `verify_connection` cô lập với timeout ngắn, kiểm tra plugin `ENABLED`, cập nhật kết quả vào DB. |
| `WorkerManager` | `uip_data_plane.worker_manager` | Vòng đời `ExecutionJob` / `ExecutionAttempt`, hạn mức đồng thời theo Tenant, retry backoff+jitter & Dead-Letter. |
| `classify_failure`, `compute_backoff_delay` | `uip_data_plane.reliability` | Phân loại `TRANSIENT`/`PERMANENT` và tính thời gian chờ hàm mũ kèm jitter. |
