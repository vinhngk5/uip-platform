# Báo Cáo Nghiệm Thu Phase 4 — Control Plane (Modular Monolith)

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 4 — Control Plane (`services/control-plane`)
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 4

1. Triển khai `services/control-plane` theo kiến trúc Modular Monolith (`domain/`, `infrastructure/`, `application/`, `modules/` 12 module, `api/` 14 routers) mà tuyệt đối không import `obsei`, `duckdb`, `docker`, `celery`, `redis`, `uip-engine-obsei` hay `uip-plugin-builtin-core`.
2. Dùng thống nhất SQLAlchemy 2.x Async + Alembic migrations + DDL PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` + tài khoản DB non-superuser).
3. Triển khai OIDC JWT/JWKS + `LocalJwksDevIssuer` (RS256, không bypass) + API Keys băm SHA-256 (tạo/xoay vòng/thu hồi) + RBAC 5 vai trò + custom roles.
4. Triển khai đủ 14 nhóm REST API `/api/v1/*` với phân trang, `Idempotency-Key`, OpenAPI Tiếng Việt, cấu trúc lỗi `{error_code, message}`, và `POST /api/v1/connections/{id}/verify` phát hành *Ephemeral Diagnostic Task* qua Outbox (`202 Accepted`) thay vì chạy plugin trong Control Plane.
5. Kiểm thử xác thực, RBAC, cô lập chéo Tenant A vs Tenant B, Alembic, và Architecture Tests.

---

## 2. Bảng Kiểm Acceptance Criteria của Phase 4

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Cài đặt `services/control-plane` (Modular Monolith: FastAPI, SQLAlchemy 2.x, Alembic, PG RLS DDL, OIDC + Local JWKS Dev Issuer, RBAC) | Đạt | `services/control-plane/src/uip_control_plane/*`, `alembic/versions/20261208_0001_initial_schema_and_rls.py` |
| Triển khai đầy đủ các module và API `/api/v1/*` với response phân trang và lỗi song ngữ (`error_code` + Tiếng Việt `message`) | Đạt | 12 module trong `modules/*`, 14 router trong `api/routers/*`, `main.py` |
| Integration tests chứng minh cô lập Tenant A vs Tenant B qua API và chuẩn bị kiểm thử PostgreSQL RLS | Đạt (API + RLS DDL) / Chờ PG Server (Live PG RLS) | `services/control-plane/tests/test_control_plane_api.py` pass; `tests/integration/test_postgres_rls.py` đã viết sẵn và skip trung thực do thiếu PostgreSQL server trong sandbox |
| Cập nhật `docs/architecture/control-plane.md`, `docs/design/multi-tenancy.md`, và `docs/reports/phase-04-report.md` | Đạt | Đã hoàn thiện cả 3 tài liệu Tiếng Việt |

---

## 3. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình workspace & đóng gói: `pyproject.toml`, `uv.lock`, `services/control-plane/pyproject.toml`, `alembic.ini`, `alembic/env.py`, `alembic/versions/20261208_0001_initial_schema_and_rls.py`.
- `services/control-plane/src/uip_control_plane/`:
  - `config.py`, `main.py` (FastAPI app factory + bilingual error handlers).
  - `domain/`: `rbac.py` (`ROLE_PERMISSIONS`, `resolve_permissions`), `models.py` (`AuthPrincipal`, `OutboxEvent`, `DiagnosticTask`).
  - `infrastructure/`: `database.py` (`set_tenant_rls_context`), `orm_models.py` (18 bảng ORM), `rls.py` (`build_enable_rls_statements`, `build_non_superuser_role_sql`), `outbox.py` (`append_outbox_event`), `auth.py` (`LocalJwksDevIssuer`, `JwtAuthVerifier`, `generate_api_key`, `hash_api_key`), `repositories.py` (`paginate_query`).
  - `application/`: `errors.py`, `services.py` (`ControlPlaneService`, `resolve_effective_tenant`, SSRF pre-check).
  - `modules/`: đủ 12 module (`identity`, `tenants`, `workspaces`, `plugins`, `connectors`, `connections`, `pipelines`, `engines`, `runtimes`, `jobs`, `secrets`, `audit`).
  - `api/`: `deps.py`, `schemas.py`, 14 routers trong `api/routers/*.py`.
- Kiểm thử: `services/control-plane/tests/test_control_plane_api.py`, `tests/integration/test_postgres_rls.py`, `tests/architecture/test_control_plane_boundaries.py`.
- Tài liệu: `docs/architecture/control-plane.md`, `docs/design/multi-tenancy.md`, `docs/reports/phase-04-report.md`, `.agent/state/PHASE_TRACKER.md`.

### 2. `Đã kiểm thử`
- `uv sync --group dev`: exit code `0` (`fastapi==0.165.2`, `sqlalchemy==2.1.10`, `alembic==1.20.1`, `aiosqlite==0.22.1`, `asyncpg==0.32.0`, `uip-control-plane==0.1.0`).
- `uv run pytest -v`: **`80 passed, 1 skipped in 10.91s`** (73 tests Phase 1–3 + 7 tests mới gồm: Alembic upgrade sạch từ đầu, Local JWKS + API Key rotate/revoke + RBAC 403 + lỗi song ngữ, cô lập chéo Tenant A vs Tenant B + `verify_connection` tạo `DiagnosticTask` & `OutboxEvent` + `Idempotency-Key`, kiểm chứng SQL DDL của RLS & non-superuser role, và 3 AST architecture tests cho Control Plane).
- `uv run ruff check .`: **`All checks passed!`** (exit code `0`).
- `uv run ruff format --check .`: **`102 files already formatted`** (exit code `0`).
- `uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core services/control-plane tests`: **`Success: no issues found in 99 source files`** (exit code `0`).

### 3. `Đang sử dụng mock`
- Các integration test API (`services/control-plane/tests/test_control_plane_api.py`) chạy trên **SQLite Async (`aiosqlite`)** kết hợp `httpx.ASGITransport` để kiểm thử xác định hoàn toàn offline khi chưa có PostgreSQL server trong sandbox.
- `LocalJwksDevIssuer` cung cấp RS256 JWKS nội bộ cho môi trường phát triển/kiểm thử thay cho OIDC Identity Provider bên ngoài (vẫn đi qua đầy đủ `JwtAuthVerifier -> RBAC -> Tenant Scope`).

### 4. `Chưa triển khai`
- Phase 5: `services/data-plane` (Outbox Relay, Celery + Redis, Worker Manager, `RuntimeManager` & Ephemeral Diagnostic Runner xử lý `connection.verify_requested` và `job.execution_requested`).
- Phase 6–8: Security & Observability nâng cao, `frontend/`, `packages/uip-sdk`, Docker Compose & CI.

### 5. `Cần hạ tầng bên ngoài`
- **PostgreSQL Server thật (non-superuser role):** Sandbox hiện không có dịch vụ PostgreSQL (`pg_isready: command not found`), nên `tests/integration/test_postgres_rls.py` (kích hoạt bằng `UIP_TEST_DATABASE_URL`) bị bỏ qua (`1 skipped`). Cần chạy lại `test_postgres_rls.py` trên PostgreSQL thật (Docker Compose ở Phase 5/8) để xác minh thực thi `FORCE ROW LEVEL SECURITY` trực tiếp trên engine PostgreSQL.

---

## 4. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run pytest -v
80 passed, 1 skipped in 10.91s

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
102 files already formatted

$ uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core services/control-plane tests
Success: no issues found in 99 source files
```

---

## 5. Giả định & Rủi ro Còn Tồn Đọng

1. **Xác nhận RLS trực tiếp trên PostgreSQL Engine:** Cần thực thi `tests/integration/test_postgres_rls.py` ngay khi khởi động được container PostgreSQL (Phase 5/8) để xác nhận không có câu lệnh nào lọt qua `FORCE ROW LEVEL SECURITY`.
2. **Hạn chế phân tách dữ liệu kiểm thử SQLite vs PostgreSQL:** SQLite không hỗ trợ `SET LOCAL` và RLS nên các kiểm thử trong sandbox bảo đảm cô lập thông qua tầng Service/Repository (`tenant_id` filter) trong khi logic gọi `set_tenant_rls_context()` đã sẵn sàng cho `postgresql`.
