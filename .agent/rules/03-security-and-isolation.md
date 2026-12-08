---
trigger: always_on
description: Quy tắc bảo mật, cô lập Plugin/Runtime, PostgreSQL RLS, bảo vệ Secret và ràng buộc DuckDB single-writer của Obsei.
---

# Quy Tắc 03: Bảo Mật, Cô Lập & Vận Hành An Toàn

## 1. Cô lập thực thi Plugin & Tác vụ chẩn đoán (`verify_connection`)

- **CẤM tuyệt đối** import động hoặc thực thi code của bất kỳ Plugin/Connector/Obsei nào bên trong tiến trình web API của `control-plane`.
- Kể cả thao tác **kiểm tra kết nối (`verify_connection`)** hoặc **khám phá schema (`discover_schema`)** từ UI/API:
  - Control Plane chỉ xác thực quyền (RBAC + Tenant scope) và cấu hình Pydantic sơ bộ.
  - Sau đó tạo một **Ephemeral Diagnostic Task** (qua Data Plane / Runtime cô lập với timeout ngắn, ví dụ 15–30s) để thực thi kiểm tra và trả kết quả về.
- Chỉ các gói plugin đã qua trạng thái `APPROVED` -> `INSTALLED` -> `ENABLED` và nằm trong danh sách được phép của image runtime mới được thực thi.

## 2. Cô lập Docker & Runtime Manager

- Tiến trình API công khai của `control-plane` **không được mount `/var/run/docker.sock`** và không giữ quyền thao tác Docker daemon.
- Chỉ `RuntimeManager` (thuộc Data Plane / Host Agent tin cậy) được gọi Docker Engine qua allowlist **tên image + SHA-256 digest** đã phê duyệt.
- Mọi Runtime Container phải áp dụng:
  - Chạy bằng user **non-root**.
  - Giới hạn `cpu` và `memory` rõ ràng.
  - `read_only: true` cho root filesystem (chỉ mount thư mục tạm/dữ liệu cần thiết).
  - Hạn chế mạng (network egress policy); không cấp quyền truy cập trực tiếp vào PostgreSQL của Control Plane.
  - Không truyền shell string từ input người dùng vào `subprocess` hoặc `docker exec`.

## 3. Bảo vệ Obsei 1.x Encrypted DuckDB (Single-Writer)

- Obsei 1.x sử dụng **Encrypted DuckDB** làm kho lưu trữ phản hồi cục bộ. DuckDB **không hỗ trợ đa tiến trình ghi đồng thời** trên cùng một tệp DB.
- Quy định bắt buộc cho `ObseiEngineAdapter` và `RuntimeManager`:
  1. Mỗi runtime execution / instance phải được cấp một **thư mục dữ liệu riêng** và **file `.duckdb` riêng**.
  2. Khóa mã hóa `OBSEI_DB_KEY` và salt ẩn danh hóa (pseudonym salt) phải được cấp phát động thông qua `SecretProvider`, không hardcode và không ghi vào log.
  3. Cấu hình tường minh `OBSEI_EGRESS_MODE` phù hợp chính sách bảo mật của Tenant/Workspace.
  4. Quản lý rõ vòng đời dọn dẹp hoặc sao lưu thư mục runtime sau khi job hoàn tất/hết hạn.

## 4. Multi-Tenancy, OIDC & Secret Management

- **PostgreSQL Row-Level Security (RLS):**
  - Mọi bảng thuộc về Tenant phải có `tenant_id` NOT NULL và bật `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`.
  - Ứng dụng phải kết nối PostgreSQL bằng **tài khoản non-superuser** (không có `BYPASSRLS`).
  - Thiết lập biến phiên giao dịch (`SET LOCAL app.current_tenant_id = ...`) trước mọi truy vấn theo tenant.
  - Phải có Integration Test chứng minh Tenant A không thể đọc/sửa/xóa tài nguyên của Tenant B kể cả khi bỏ sót điều kiện `WHERE` ở tầng ứng dụng.
- **OIDC & Local Dev Auth:**
  - Production xác thực JWT bằng JWKS tin cậy từ OIDC provider; API keys lưu dạng hash (SHA-256 / Argon2) hỗ trợ thu hồi & xoay vòng.
  - Chế độ Local Dev phải dùng **Local JWKS / Dev Token Issuer** đi qua **cùng một middleware JWT -> RBAC -> RLS**, không viết nhánh `if dev_mode: return admin` bỏ qua kiểm tra quyền.
- **Secrets & SSRF:**
  - Mọi credential chỉ lưu dưới dạng `SecretReference` (`id`, `tenant_id`, `provider`, `secret_key`, `version`). Không lưu plaintext secret vào bảng cấu hình hay trả ra API/log.
  - Mọi URL đầu vào của connector (REST API, Webhook) phải qua bộ kiểm tra **chống SSRF** (chặn loopback `127.0.0.0/8`, `::1`, link-local `169.254.0.0/16` metadata cloud, và dải IP nội bộ RFC1918 trừ khi được quản trị viên platform cho phép tường minh theo policy).
  - Mọi đường dẫn tệp (CSV/JSONL local connector) phải kiểm tra **chống Path Traversal** trong phạm vi thư mục workspace được phép.
