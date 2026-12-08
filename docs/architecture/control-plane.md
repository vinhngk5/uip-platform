# Kiến Trúc Control Plane (Modular Monolith)

> **Trạng thái:** Đã hoàn thiện kiến trúc tại **Phase 0** và triển khai hoàn chỉnh trong `services/control-plane` tại **Phase 4**.

## 1. Vai trò và Giới hạn Trách nhiệm

**Control Plane** (`services/control-plane`) là trung tâm điều hành duy nhất cho cấu hình, danh tính, phân quyền và quản lý trạng thái của nền tảng UIP. Control Plane được thiết kế theo mô hình **Modular Monolith** (một đơn vị triển khai độc lập nhưng chia ranh giới module nghiệp vụ rõ ràng).

### Nguyên tắc Bất biến của Control Plane

1. **Không thực thi dữ liệu dài hạn:** Tuyệt đối không chạy pipeline ETL, xử lý batch hay kết nối trực tiếp tới hệ thống nguồn/đích của người dùng trong tiến trình FastAPI.
2. **Không import hoặc thực thi mã Plugin/Obsei:** Ngay cả tác vụ `verify_connection` hay `discover_schema` cũng chỉ được xác thực quyền và schema Pydantic sơ bộ tại Control Plane, sau đó phát hành thành *Ephemeral Diagnostic Task* cho Data Plane xử lý.
3. **Không truy cập Docker Socket:** Tiến trình API công khai của Control Plane không bao giờ được mount `/var/run/docker.sock`.
4. **Không gọi dịch vụ ngoài bên trong DB Transaction:** Mọi yêu cầu thực thi bất đồng bộ phải được ghi vào bảng `outbox_events` trong cùng một giao dịch PostgreSQL với bản ghi `execution_jobs` để đảm bảo nguyên tử.

---

## 2. Tổ chức 12 Module Nghiệp vụ Nội bộ

Thay vì tách 12 microservice rời rạc gây phức tạp vận hành sớm, Control Plane tổ chức mã nguồn thành các module cô lập theo miền nghiệp vụ dưới `services/control-plane/src/uip_control_plane/modules/`:

| STT | Module | Trách nhiệm chính | Tiền tố API |
|---|---|---|---|
| 1 | `identity` | Xác thực OIDC JWT/JWKS, API keys (băm SHA-256/Argon2), Service identities, Local JWKS Dev Issuer | `/api/v1/auth/` |
| 2 | `tenants` | Quản lý `Tenant`, trạng thái kích hoạt, hạn mức tài nguyên (quotas) | `/api/v1/tenants/` |
| 3 | `workspaces` | Quản lý `Workspace` trực thuộc `Tenant`, gán thành viên & vai trò RBAC | `/api/v1/workspaces/` |
| 4 | `plugins` | Đăng ký `Plugin` / `PluginVersion`, kiểm tra manifest, SHA-256, máy trạng thái 8 bước | `/api/v1/plugins/` |
| 5 | `connectors` | Quản lý `ConnectorDefinition` (chỉ đọc từ plugin) và `ConnectorInstance` trong pipeline | `/api/v1/connectors/` |
| 6 | `connections` | Quản lý `Connection` tái sử dụng cấp Workspace, gắn `SecretReference`, tạo tác vụ `verify_connection` | `/api/v1/connections/` |
| 7 | `pipelines` | Quản lý `PipelineDefinition` theo phiên bản và vòng đời (`DRAFT` -> `RETIRED`) | `/api/v1/pipelines/` |
| 8 | `engines` | Quản lý `ExecutionEngine` (`obsei`, `mock`) và ma trận tương thích năng lực | `/api/v1/engines/` |
| 9 | `runtimes` | Quản lý danh mục `Runtime` (image allowlist, SHA-256 digest, giới hạn CPU/RAM) | `/api/v1/runtimes/` |
| 10 | `jobs` | Quản lý `ExecutionJob`, `ExecutionAttempt`, `OutboxEvent`, hủy/thử lại job | `/api/v1/jobs/` |
| 11 | `secrets` | Quản lý `SecretReference` (metadata tham chiếu, tuyệt đối không lưu/trả secret thô) | `/api/v1/secrets/` |
| 12 | `audit` | Ghi và truy vấn `AuditEvent` không thể sửa đổi cho mọi thao tác nhạy cảm | `/api/v1/audit/` |

---

## 3. Phân tầng Nội bộ & Giao thức API

Mỗi module trong Control Plane tuân theo phân tầng nghiêm ngặt để bảo vệ ranh giới kiến trúc:

```text
API Layer (FastAPI Routers, Pydantic DTOs, RBAC Dependencies)
   │  [Không chứa logic nghiệp vụ; ánh xạ lỗi sang {error_code, message}]
   ▼
Application Layer (Use-case Services, Transaction Boundaries, Outbox Publishing)
   │  [Điều phối nghiệp vụ, kiểm tra quyền theo Tenant/Workspace, ghi AuditEvent]
   ▼
Domain Layer (uip-core Entities, State Machines, Domain Exceptions)
   │  [Thuần Python + Pydantic, không phụ thuộc FastAPI hay SQLAlchemy]
   ▼
Infrastructure Layer (SQLAlchemy 2.x Async Repositories, PostgreSQL RLS Session, S3 Client)
```

### Quy chuẩn Phản hồi API

- **Mô hình I/O:** Thống nhất `async`/`await` xuyên suốt FastAPI và SQLAlchemy 2.x (`psycopg` v3 async hoặc `asyncpg`), tránh lỗi trộn lẫn sync/async.
- **Phân trang chuẩn:** Mọi danh sách hỗ trợ `page`, `page_size`, `sort_by`, `sort_order` và các bộ lọc tường minh, trả về `{items, total, page, page_size}`.
- **Cấu trúc lỗi song ngữ bắt buộc:** Mọi ngoại lệ HTTP trả về cấu trúc đồng nhất gồm mã máy đọc Tiếng Anh in hoa (`error_code`) và thông báo Tiếng Việt rõ nghĩa (`message`), kèm `request_id` và `trace_id`:

```json
{
  "error_code": "PLUGIN_NOT_APPROVED",
  "message": "Plugin chưa được quản trị viên nền tảng phê duyệt nên không thể cài đặt hoặc kích hoạt.",
  "details": {
    "plugin_id": "uip-plugin-builtin-core",
    "current_status": "VALIDATED"
  },
  "request_id": "req_01J...",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

---

## 4. Ánh xạ Triển khai `services/control-plane` (Phase 4)

| Thành phần | Đường dẫn | Trách nhiệm thực thi |
|---|---|---|
| Ứng dụng FastAPI & Error Handlers | `uip_control_plane.main` | Khởi tạo `create_app()`, ánh xạ `UIPCoreError` -> HTTP status + `{error_code, message}` Tiếng Việt. |
| 14 Routers REST API `/api/v1/*` | `uip_control_plane.api.routers` | Định tuyến HTTP mỏng, không chứa logic nghiệp vụ hay truy cập SQLAlchemy trực tiếp. |
| Tầng Dịch vụ Ứng dụng | `uip_control_plane.application.services` | `ControlPlaneService`, cô lập `tenant_id`, ghi `OutboxEventORM` & `AuditEventORM` trong cùng giao dịch. |
| 12 Module Nghiệp vụ | `uip_control_plane.modules.*` | Facade ranh giới cho `identity`, `tenants`, `workspaces`, `plugins`, `connectors`, `connections`, `pipelines`, `engines`, `runtimes`, `jobs`, `secrets`, `audit`. |
| Xác thực & RBAC | `uip_control_plane.infrastructure.auth`, `domain.rbac` | `LocalJwksDevIssuer` (RS256), `JwtAuthVerifier`, API Keys băm SHA-256, ma trận RBAC 5 vai trò + custom roles. |
| CSDL Async, Alembic & RLS | `uip_control_plane.infrastructure.{database,orm_models,rls,outbox}` | SQLAlchemy 2.x Async, `alembic/versions/20261208_0001_initial_schema_and_rls.py`, `FORCE ROW LEVEL SECURITY`. |
