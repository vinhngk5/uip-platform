# Thiết Kế Đa Người Thuê (Multi-Tenancy) & Phân Quyền (RBAC)

> **Trạng thái:** Đã triển khai và kiểm chứng tại **Phase 4** (`services/control-plane`).

## 1. Phân cấp `Platform -> Tenant -> Workspace`

Nền tảng UIP cô lập tài nguyên theo mô hình 3 cấp chặt chẽ:

- **Cấp `Platform`:** Quản lý các thực thể dùng chung toàn hệ thống (`Tenant`, `Plugin`, `PluginVersion`, `ConnectorDefinition`, `ExecutionEngine`, `Runtime`, `Worker`) do `Platform Admin` điều hành.
- **Cấp `Tenant`:** Đơn vị cô lập dữ liệu cứng cao nhất. Mọi tài nguyên của người thuê (`Workspace`, `Connection`, `ConnectorInstance`, `SecretReference`, `PipelineDefinition`, `ExecutionJob`, `ExecutionAttempt`, `DiagnosticTask`, `ApiKey`) đều gắn cột `tenant_id NOT NULL`.
- **Cấp `Workspace`:** Không gian làm việc logic trong một `Tenant` dùng để gom nhóm `Connection` và `PipelineDefinition`.

---

## 2. Mô hình RBAC & Quyền Tường minh

Định nghĩa tại `uip_control_plane.domain.rbac` với 5 vai trò hệ thống (`SystemRole`) và hỗ trợ vai trò tùy chỉnh lưu trong bảng `roles`:

| Vai trò | Phạm vi & Quyền tiêu biểu |
|---|---|
| `PLATFORM_ADMIN` | Toàn bộ quyền nền tảng (`tenant:*`, `plugin:approve`, `runtime:write`, `engine:write`, v.v.). |
| `TENANT_ADMIN` | Quản trị toàn diện trong `Tenant` mình (`auth:manage`, `workspace:write`, `secret:write`, `audit:read`, v.v.). Không thể phê duyệt Plugin hay tạo Tenant mới. |
| `DEVELOPER` | Quản lý `connector:create`, `connection:write`, `connection:verify`, `pipeline:write`, `pipeline:deploy`, `job:run`, `secret:read`. |
| `OPERATOR` | Vận hành & giám sát (`connection:verify`, `job:run`, `job:cancel`, `worker:read`, `audit:read`). |
| `VIEWER` | Chỉ đọc metadata (`workspace:read`, `plugin:read`, `connector:read`, `connection:read`, `pipeline:read`, `job:read`). |

### Luồng Xác thực Thống nhất (Không Auth Bypass)

Cả **OIDC Provider (Production)** và **`LocalJwksDevIssuer` (Local Dev)** đều đi qua đúng một đường ống:
`Bearer JWT (RS256) / X-API-Key (SHA-256) -> JwtAuthVerifier -> AuthPrincipal -> require_permission(...) -> resolve_effective_tenant(...) -> set_tenant_rls_context(...)`.

---

## 3. Cô lập Dữ liệu Bằng PostgreSQL Row-Level Security (RLS)

1. **Tài khoản DB Non-Superuser:** Triển khai `build_non_superuser_role_sql()` tạo tài khoản với `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS` để không thể bỏ qua RLS.
2. **Kích hoạt RLS bắt buộc (`uip_control_plane.infrastructure.rls` & Alembic `20261208_0001`):**
   - Toàn bộ 9 bảng thuộc Tenant (`workspaces`, `secret_references`, `connections`, `connector_instances`, `pipelines`, `execution_jobs`, `execution_attempts`, `diagnostic_tasks`, `api_keys`) bật `ENABLE ROW LEVEL SECURITY` và `FORCE ROW LEVEL SECURITY` với policy kiểm tra `tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')`.
   - 4 bảng hỗn hợp (`roles`, `users`, `outbox_events`, `audit_events`) bật RLS cho phép bản ghi cấp nền tảng (`tenant_id IS NULL`) hoặc khớp `app.current_tenant_id`.
3. **Gắn ngữ cảnh giao dịch:** `set_tenant_rls_context(session, tenant_id)` gọi `SELECT set_config('app.current_tenant_id', :tid, true)` trên PostgreSQL.
4. **Kiểm chứng chéo Tenant:**
   - Đã kiểm chứng qua API (`test_cross_tenant_isolation_plugins_verify_outbox_and_idempotency`): Tenant B nhận danh sách rỗng (`total=0`), `404` khi truy cập ID tài nguyên của Tenant A và `403 TENANT_ACCESS_DENIED` khi cố truyền `?tenant_id=<tenant_a>`.
   - Đã chuẩn bị test RLS PostgreSQL thực tế tại `tests/integration/test_postgres_rls.py` (chạy bằng `UIP_TEST_DATABASE_URL`).
