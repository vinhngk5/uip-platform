# Bảng Theo Dõi Tiến Độ Theo Phase — Universal Integration Platform (UIP)

> **Quy tắc cập nhật:** Coding Agent bắt buộc cập nhật tệp này trước khi báo cáo kết thúc mỗi Phase. Chỉ được phép chuyển sang Phase tiếp theo khi Phase hiện tại có trạng thái `APPROVED` (do người dùng xác nhận) hoặc khi bắt đầu Phase 0 từ trạng thái `READY`.

## Tổng quan 9 Phases

| Phase | Tên Phase | Trạng thái | Báo cáo nghiệm thu | Ghi chú |
|---|---|---|---|---|
| **Phase 0** | Kiểm toán Repository & Nền tảng Kiến trúc | `APPROVED` | `docs/reports/phase-00-report.md` | Đã nghiệm thu: kiểm toán repo, introspect `obsei==1.1.1`, hoàn thiện docs & ADR-001..008 |
| **Phase 1** | Core (`uip-core`) — Domain & Contracts | `APPROVED` | `docs/reports/phase-01-report.md` | Đã nghiệm thu: `packages/uip-core`, 17 tests pass, `ruff` & `mypy --strict` pass |
| **Phase 2** | Hệ thống Plugin & Connector | `APPROVED` | `docs/reports/phase-02-report.md` | Đã nghiệm thu: `uip-plugin-sdk` + 7 connectors, 62 tests & wheel build pass |
| **Phase 3** | Engine Abstraction & Obsei 1.x Adapter | `APPROVED` | `docs/reports/phase-03-report.md` | Đã nghiệm thu: `uip-engine-obsei` (`ObseiEngineAdapter`, `MockEngineAdapter`, Registry, Transforms), 73 tests pass |
| **Phase 4** | Control Plane (FastAPI, PG RLS, RBAC) | `APPROVED` | `docs/reports/phase-04-report.md` | Đã nghiệm thu: `services/control-plane` (12 modules, 14 routers, Alembic + RLS DDL), 80 passed / 1 skipped (PG RLS live) |
| **Phase 5** | Data Plane, Outbox, Celery & Runtime Manager | `AWAITING_REVIEW` | `docs/reports/phase-05-report.md` | Đã triển khai `services/data-plane` (OutboxRelay, Celery, WorkerManager, RuntimeManager, Diagnostics), 87 passed / 1 skipped |
| **Phase 6** | Bảo mật nâng cao & Khả năng quan sát | `PENDING` | `docs/reports/phase-06-report.md` | Chờ Phase 5 `APPROVED` |
| **Phase 7** | Giao diện Quản trị (VN) & Python SDK | `PENDING` | `docs/reports/phase-07-report.md` | Chờ Phase 6 `APPROVED` |
| **Phase 8** | Đóng gói Docker, Hardening & CI/CD | `PENDING` | `docs/reports/phase-08-report.md` | Chờ Phase 7 `APPROVED` |

---

## Chi tiết Tiêu chí Nghiệm thu (Acceptance Criteria) từng Phase

### Phase 0 – Kiểm toán Repository & Nền tảng Kiến trúc (`APPROVED`)
- [x] Kiểm tra toàn bộ workspace hiện tại và ghi nhận trạng thái Greenfield / Existing files.
- [x] Khởi tạo cấu hình `uv` workspace root (`pyproject.toml`) tối thiểu để kiểm thử và cài đặt `obsei>=1.1.0,<2.0.0`.
- [x] Introspect trực tiếp mã nguồn, CLI (`obsei --help`, `init`, `run`, `serve`, `doctor`), cấu hình `obsei.yaml` và cơ chế Encrypted DuckDB (`OBSEI_DB_KEY`, `OBSEI_EGRESS_MODE`) của gói `obsei` thực tế.
- [x] Hoàn thiện tài liệu kiến trúc Phase 0 trong `docs/architecture/` và `docs/decisions/ADR-001`..`ADR-008` kèm sơ đồ Mermaid Tiếng Việt (System Context, Component, Domain Model, Data Flow, Plugin Lifecycle, Execution Sequence, Docker Deployment).
- [x] Tạo `docs/reports/phase-00-report.md` phân loại rõ 5 nhãn trạng thái.

### Phase 1 – Core (`APPROVED`)
- [x] Cài đặt `packages/uip-core` với đầy đủ Domain entities, `SourceConnector`, `SinkConnector`, `IntegrationRecord`, `ConnectorCapability`, `PluginManifest`, `EngineAdapter` contract, state machines và exceptions chuẩn (`error_code` + Vietnamese `message`).
- [x] Unit tests cho toàn bộ Core contracts và state transitions đạt 100% pass.
- [x] Architecture test chứng minh `uip-core` chỉ dùng Python stdlib + `pydantic>=2.0`, hoàn toàn không import FastAPI/Obsei/Docker/SQLAlchemy/Redis/Celery.
- [x] Cập nhật `docs/design/domain-model.md`, `docs/design/core-contracts.md`, và `docs/reports/phase-01-report.md`.

### Phase 2 – Plugin & Connector System (`APPROVED`)
- [x] Cài đặt `packages/uip-plugin-sdk` và cơ chế discovery (Python entry points), validation, versioning, `ConnectorDefinition` / `Connection` / `ConnectorInstance`.
- [x] Cài đặt `ConnectorContractTestSuite` và bộ connector khởi đầu (CSV, JSON/JSONL, REST API, SQL nếu khả thi; Output: JSONL, Webhook, SQL nếu khả thi).
- [x] Chứng minh phát triển và đăng ký connector mới không cần sửa `uip-core`.
- [x] Cập nhật `docs/design/plugin-system.md`, `docs/design/connector-system.md`, `docs/development/phat-trien-*.md`, và `docs/reports/phase-02-report.md`.

### Phase 3 – Engine Abstraction & Obsei (`APPROVED`)
- [x] Cài đặt `packages/uip-engine-obsei` (`ObseiEngineAdapter`, ánh xạ `IntegrationRecord`, cấp phát DuckDB dir + `OBSEI_DB_KEY` riêng) và `MockEngineAdapter`.
- [x] Cài đặt Engine Registry, Capability Negotiation và Compatibility Matrix.
- [x] Kiểm thử chứng minh Obsei chạy qua adapter độc lập và `MockEngineAdapter` thay thế được mà không sửa `uip-core` hay connectors.
- [x] Cập nhật `docs/design/engine-abstraction.md`, `docs/development/phat-trien-engine.md`, và `docs/reports/phase-03-report.md`.

### Phase 4 – Control Plane (`APPROVED`)
- [x] Cài đặt `services/control-plane` (Modular Monolith: FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL RLS non-superuser, OIDC + Local JWKS Dev Issuer, RBAC).
- [x] Triển khai đầy đủ các module và API `/api/v1/*` với response phân trang và lỗi song ngữ (`error_code` + Tiếng Việt `message`).
- [x] Integration tests chứng minh cô lập Tenant A vs Tenant B qua API (và sẵn test `test_postgres_rls.py` + test DDL RLS; live PG server cần hạ tầng ngoài).
- [x] Cập nhật `docs/architecture/control-plane.md`, `docs/design/multi-tenancy.md`, và `docs/reports/phase-04-report.md`.

### Phase 5 – Data Plane & Job Management (`AWAITING_REVIEW`)
- [x] Cài đặt `services/data-plane` (Transactional Outbox + Relay, Celery + Redis, Worker Manager, `RuntimeManager` với Docker image/digest allowlist và Ephemeral Diagnostic Task cho `verify_connection`).
- [x] Kiểm thử submit job từ Control Plane -> Outbox -> Celery -> Runtime thực thi độc lập, thử lại exponential backoff + jitter, và lỗi Runtime không làm sập Control Plane.
- [x] Cập nhật `docs/architecture/data-plane.md`, `docs/design/runtime-management.md`, `docs/design/job-management.md`, và `docs/reports/phase-05-report.md`.

### Phase 6 – Bảo mật & Khả năng quan sát (`PENDING`)
- [ ] Cài đặt `SecretProvider` (Env & Docker Secrets), phê duyệt plugin + SHA-256, chống SSRF/Path Traversal, JSON structured logs, Prometheus metrics, OpenTelemetry tracing, Audit logs.
- [ ] Security tests chứng minh không rò rỉ secret, chặn SSRF, chặn Path Traversal, chặn plugin chưa phê duyệt.
- [ ] Cập nhật `docs/design/security.md`, `docs/operations/secrets.md`, `docs/operations/monitoring.md`, và `docs/reports/phase-06-report.md`.

### Phase 7 – Giao diện Quản trị (Tiếng Việt) & Python SDK (`PENDING`)
- [ ] Cài đặt `frontend/` (React + TypeScript + Vite) 100% Tiếng Việt với đầy đủ 8 màn hình quản trị, trạng thái loading/empty/success/error và kiểm tra phân quyền.
- [ ] Cài đặt `packages/uip-sdk` tách biệt hoàn toàn với ORM/engine, có typing đầy đủ, ví dụ và tests.
- [ ] Cập nhật `docs/development/bat-dau.md` và `docs/reports/phase-07-report.md`.

### Phase 8 – Đóng gói Docker, Hardening & CI (`PENDING`)
- [ ] Hoàn thiện Dockerfiles (non-root, multi-stage) cho `uip-control-plane`, `uip-frontend`, `uip-worker`, `uip-obsei-runtime` và `docker-compose.yml` với healthchecks, resource limits, volumes.
- [ ] Hoàn thiện CI pipeline (ruff, mypy/pyright, pytest, pip-audit/security scan), kịch bản backup/recovery DuckDB & PostgreSQL.
- [ ] Kiểm thử dựng hệ thống sạch từ đầu và báo cáo `docs/reports/phase-08-report.md`.
