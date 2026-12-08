# Báo Cáo Nghiệm Thu Phase 5 — Data Plane, Outbox, Celery & Runtime Manager

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 5 — Data Plane (`services/data-plane`), Transactional Outbox Relay, Celery & `RuntimeManager`
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 5

1. Thêm `services/data-plane` vào `uv` workspace với tách biệt hoàn toàn khỏi `services/control-plane` (Control Plane tuyệt đối không import `data_plane`, `celery`, `redis`, `docker`, `obsei`).
2. Triển khai `OutboxRelay` đọc `outbox_events` (`PENDING`, dùng `FOR UPDATE SKIP LOCKED` trên PostgreSQL), chuyển `ExecutionJob` `CREATED -> QUEUED` và đẩy task sang ứng dụng `Celery` thực tế (queues tách biệt `pipeline_jobs` & `diagnostics`).
3. Triển khai `WorkerManager` (vòng đời `ExecutionJob`/`ExecutionAttempt`, hạn mức đồng thời theo Tenant, phân loại lỗi `TRANSIENT`/`PERMANENT`, thử lại exponential backoff + jitter, `DeadLetterRecordDB`) và `EphemeralDiagnosticRunner` cho `verify_connection` timeout ngắn.
4. Triển khai `RuntimeManager` + `DockerRuntimeBackend` với allowlist image/SHA-256 digest, chặn credentials DB Control Plane, hardening container (non-root `10001:10001`, `read_only=True`, `cap_drop=["ALL"]`, `no-new-privileges`, không mount `/var/run/docker.sock`, lệnh argv list, dọn thư mục runtime/DuckDB).
5. Kiểm thử E2E Control Plane -> Outbox -> Celery -> Obsei/Worker/Diagnostics -> DB, kiểm thử sập Runtime không làm sập Control Plane, và Architecture Tests.

---

## 2. Bảng Kiểm Acceptance Criteria của Phase 5

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Cài đặt `services/data-plane` (Transactional Outbox + Relay, Celery + Redis, Worker Manager, `RuntimeManager` với Docker image/digest allowlist và Ephemeral Diagnostic Task cho `verify_connection`) | Đạt | `services/data-plane/src/uip_data_plane/{outbox_relay,celery_app,worker_manager,runtime_manager,diagnostics,reliability,db_models}.py` |
| Kiểm thử submit job từ Control Plane -> Outbox -> Celery -> Runtime thực thi độc lập, thử lại exponential backoff + jitter, và lỗi Runtime không làm sập Control Plane | Đạt | `test_outbox_celery_worker_e2e.py` & `test_runtime_isolation_and_security.py` (87 passed) |
| Cập nhật `docs/architecture/data-plane.md`, `docs/design/runtime-management.md`, `docs/design/job-management.md`, và `docs/reports/phase-05-report.md` | Đạt | Đã hoàn thiện cả 4 tài liệu Tiếng Việt |

---

## 3. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình workspace: `pyproject.toml`, `uv.lock`, `services/data-plane/pyproject.toml`.
- Mã nguồn `services/data-plane/src/uip_data_plane/`:
  - `config.py`, `db_models.py` (gồm `DeadLetterRecordDB`), `reliability.py` (`FailureKind`, `classify_failure`, `compute_backoff_delay`, `RuntimeSecurityError`, `TenantQuotaExceededError`).
  - `celery_app.py`, `outbox_relay.py` (`OutboxRelay`), `diagnostics.py` (`EphemeralDiagnosticRunner`), `runtime_manager.py` (`RuntimeManager`, `DockerRuntimeBackend`, `RuntimeContainerSpec`), `worker_manager.py` (`WorkerManager`).
- Bổ sung trường `exit_code`, `error_code`, `error_message` vào `ExecutionAttemptResponse` trong `services/control-plane/src/uip_control_plane/api/schemas.py` để API trả đầy đủ thông tin chẩn đoán attempt.
- Kiểm thử & Kiến trúc:
  - `services/data-plane/tests/{test_outbox_celery_worker_e2e,test_runtime_isolation_and_security}.py`.
  - `tests/architecture/test_data_plane_boundaries.py`.
- Tài liệu: `docs/architecture/data-plane.md`, `docs/design/runtime-management.md`, `docs/design/job-management.md`, `docs/reports/phase-05-report.md`, `.agent/state/PHASE_TRACKER.md`.

### 2. `Đã kiểm thử`
- `uv sync --group dev`: exit code `0` (`celery==5.7.0`, `redis==8.2.0`, `docker==7.2.0`, `uip-data-plane==0.1.0`).
- `uv run pytest -v`: **`87 passed, 1 skipped in 17.75s`** (80 tests Phase 1–4 + 7 tests mới Phase 5 gồm: luồng E2E Control Plane -> Outbox -> Celery -> `ObseiEngineAdapter` & `EphemeralDiagnosticRunner`, retry backoff+jitter -> `RETRYING` -> `FAILED` + `DeadLetterRecordDB`, hạn mức đồng thời Tenant, allowlist image/digest, chặn credentials DB Control Plane, hardening `RuntimeContainerSpec`, sập Runtime `exit_code=137` không làm sập Control Plane, và 3 AST architecture tests; 1 skipped là `test_postgres_rls.py` chờ PostgreSQL server).
- `uv run ruff check .`: **`All checks passed!`** (exit code `0`).
- `uv run ruff format --check .`: **`114 files already formatted`** (exit code `0`).
- `uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core services/control-plane services/data-plane tests`: **`Success: no issues found in 111 source files`** (`strict = true`, `python_version = "3.11"`, exit code `0`).

### 3. `Đang sử dụng mock`
- Trong môi trường sandbox không có Redis và Docker Daemon đang chạy:
  - Celery sử dụng chế độ `task_always_eager=True` (`celery_app.tasks[task_name].delay(payload)`) trong `test_outbox_celery_worker_e2e.py`.
  - `RuntimeManager` sử dụng `_InspectableBackend` (triển khai `RuntimeBackend`) để kiểm chứng `RuntimeContainerSpec` và mô phỏng crash `exit_code=137` trong `test_runtime_isolation_and_security.py`.
  - `_TestSecretProvider` giả lập `SecretProvider` trước khi triển khai provider chính thức tại Phase 6.

### 4. `Chưa triển khai`
- Phase 6: Security & Observability (`SecretProvider` Env & Docker Secrets, plugin approval/SHA-256 verification nâng cao, SSRF DNS check, JSON structured logging, Prometheus metrics, OpenTelemetry tracing, Security test suite).
- Phase 7: `frontend/` (React + TypeScript + Vite 100% Tiếng Việt) & `packages/uip-sdk`.
- Phase 8: Dockerfiles (non-root, multi-stage), `docker-compose.yml`, CI pipeline & backup/recovery scripts.

### 5. `Cần hạ tầng bên ngoài`
- **Redis Server & Celery Worker tiến trình riêng:** Sandbox không cài `redis-server`, nên cần Redis thật (qua Docker Compose ở Phase 8) để kiểm thử phân phối qua broker Redis thực tế.
- **Docker Daemon (`/var/run/docker.sock`):** Trong sandbox không truy cập được Docker daemon (`dial unix /var/run/docker.sock: connect: no such file or directory`), nên `DockerRuntimeBackend` chưa chạy tạo container thật trong sandbox (cần kiểm chứng thực tế tại Phase 8).
- **PostgreSQL Server:** Cần để kiểm chứng `FOR UPDATE SKIP LOCKED` của `OutboxRelay` và `test_postgres_rls.py`.

---

## 4. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
114 files already formatted

$ uv run pytest -v
87 passed, 1 skipped in 17.75s

$ uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core services/control-plane services/data-plane tests
Success: no issues found in 111 source files
```

---

## 5. Giả định & Rủi ro Còn Tồn Đọng

1. **Tương thích `task_always_eager` với `Celery.send_task`:** Đã phát hiện và xử lý trong `OutboxRelay._dispatch_to_broker` rằng Celery `send_task()` bỏ qua `task_always_eager=True` và cố kết nối Redis; do đó ở chế độ eager cần gọi qua `celery_app.tasks[task_name].delay(payload)` trong khi production dùng `send_task(..., queue=...)`.
2. **Triển khai thực tế `DockerRuntimeBackend` với `uip-obsei-runtime`:** Cần dựng container image `uip-obsei-runtime` (cài sẵn `OBSEI_DUCKDB_EXTENSIONS`) ở Phase 8 để kiểm chứng `DockerRuntimeBackend` chạy thật trên Docker Daemon.
