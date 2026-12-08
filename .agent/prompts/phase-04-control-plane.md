# PROMPT GIAO VIỆC: PHASE 4 – CONTROL PLANE (MODULAR MONOLITH)

**Điều kiện tiên quyết:** Phase 3 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 4** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 8, Part 10, Part 11, Part 18.1):

## Phạm vi triển khai
1. Triển khai `services/control-plane/` theo cấu trúc Modular Monolith (`api/`, `application/`, `domain/`, `infrastructure/`, `modules/*`).
2. Triển khai SQLAlchemy 2.x models (async nhất quán), Alembic migrations, và chính sách **PostgreSQL Row-Level Security (RLS)** với vai trò DB **non-superuser** cho mọi bảng sở hữu bởi Tenant.
3. Triển khai Xác thực & Phân quyền:
   - OIDC JWT validation (JWKS) + API Keys (hash an toàn, rotation/revocation) + Service identities.
   - Local JWKS / Dev Token Issuer cho môi trường phát triển (đi qua đúng pipeline JWT -> RBAC -> RLS).
   - RBAC đầy đủ (`Platform Admin`, `Tenant Admin`, `Developer`, `Operator`, `Viewer` + custom roles).
4. Triển khai đầy đủ API `/api/v1/*` (có phân trang, lọc, sắp xếp, idempotency key, OpenAPI tiếng Việt, lỗi `{error_code, message}`): `/auth/`, `/tenants/`, `/workspaces/`, `/plugins/`, `/connectors/`, `/connections/`, `/pipelines/`, `/engines/`, `/runtimes/`, `/jobs/`, `/workers/`, `/secrets/`, `/audit/`, `/health/`.
5. Đảm bảo endpoint `verify_connection` chỉ validate + phát hành Ephemeral Diagnostic Task (không chạy code plugin trong Control Plane).
6. Viết Integration tests (bao gồm test chứng minh cô lập Tenant A vs Tenant B ở cả API và SQL/RLS); cập nhật `docs/architecture/control-plane.md`, `docs/design/multi-tenancy.md`; lập `docs/reports/phase-04-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
