# PROMPT GIAO VIỆC: PHASE 5 – DATA PLANE, OUTBOX & RUNTIME MANAGER

**Điều kiện tiên quyết:** Phase 4 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 5** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 2.2, Part 13, Part 14):

## Phạm vi triển khai
1. Triển khai **Transactional Outbox** trong Control Plane DB và **Outbox Relay** đảm bảo phát hành job tin cậy sang Redis/Celery (tránh mất job hoặc tạo job trùng khi retry API).
2. Triển khai `services/data-plane/`:
   - Celery Workers + Worker Manager.
   - Job state machine (`CREATED -> QUEUED -> RUNNING -> SUCCEEDED | FAILED | CANCELLED | RETRYING`), exponential backoff + randomized jitter, max retries, failure classification, timeouts, concurrency limits, per-tenant quotas, dead-letter records.
   - Ephemeral Diagnostic Runner thực thi `verify_connection` và `discover_schema` cô lập thay cho Control Plane.
   - `RuntimeManager` giao tiếp Docker daemon (tách khỏi tiến trình API Control Plane) với allowlist image/digest, non-root, CPU/memory limits, read-only root FS, network restriction, thu thập logs và dọn dẹp runtime/DuckDB directory.
   - Đảm bảo Runtime container **không giữ credentials PostgreSQL của Control Plane**.
3. Kiểm thử end-to-end luồng submit job từ Control Plane -> Outbox -> Celery -> Worker/Runtime -> cập nhật trạng thái authoritative trong PostgreSQL, và kịch bản chứng minh lỗi Runtime không làm sập Control Plane.
4. Cập nhật `docs/architecture/data-plane.md`, `docs/design/runtime-management.md`, `docs/design/job-management.md`; lập `docs/reports/phase-05-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
