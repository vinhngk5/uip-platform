# ADR-007: Kiến Trúc Bảo Mật, Multi-Tenancy RLS, OIDC & Secret Isolation

- **Trạng thái:** Đã chấp nhận (Phase 0, triển khai ở Phase 4 & Phase 6)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Nền tảng UIP phục vụ nhiều tổ chức (`Tenant`) và nhiều không gian làm việc (`Workspace`) trên cùng một cụm Control Plane, đồng thời lưu tham chiếu thông tin xác thực nhạy cảm và tiếp nhận URL/đường dẫn tệp cấu hình từ người dùng. Bất kỳ lỗ hổng rò rỉ chéo tenant, lộ secret hay SSRF đều gây hậu quả nghiêm trọng.

## 2. Quyết định

1. **Xác thực đồng nhất OIDC + Local JWKS Dev Issuer:** Production xác thực JWT qua JWKS từ OIDC Provider tin cậy; hỗ trợ API key lưu dạng hash an toàn (có thu hồi & xoay vòng). Môi trường phát triển cục bộ dùng **Local JWKS Dev Issuer** đi qua **cùng một chuỗi middleware JWT -> RBAC -> RLS**, tuyệt đối không viết cờ tắt bỏ qua xác thực.
2. **Đa người thuê theo chiều sâu (Defense-in-Depth + PostgreSQL RLS):** Kiểm tra `tenant_id` ở tầng API, Application Service, Repository và kích hoạt `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` trên toàn bộ bảng thuộc Tenant; ứng dụng kết nối bằng tài khoản PostgreSQL **non-superuser** (không `BYPASSRLS`), gán `SET LOCAL app.current_tenant_id` mỗi giao dịch.
3. **Cô lập Bí mật (`SecretProvider`):** Bảng `Connection` và cấu hình chỉ lưu `SecretReference`. Tuyệt đối không lưu plaintext secret vào cấu hình, không ghi vào log JSON, không trả về qua REST API. Hỗ trợ Env (dev) và Docker Secrets (container) với điểm mở rộng cho Vault/KMS.
4. **Chống SSRF & Path Traversal:** Mọi URL đầu vào của connector phải chặn dải loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`) và IP nội bộ RFC1918 (trừ ngoại lệ được quản trị viên cho phép tường minh); mọi đường dẫn tệp cục bộ phải chuẩn hóa và khóa trong thư mục workspace hợp lệ.

## 3. Phương án Đã Cân nhắc

- **Chỉ lọc `WHERE tenant_id = ...` ở tầng Python/ORM:** Bị loại vì một truy vấn quên điều kiện lọc ở repository sẽ gây rò rỉ dữ liệu chéo tenant.
- **Dùng cờ `DEV_BYPASS_AUTH=true` ở local:** Bị loại vì che giấu lỗi phân quyền RBAC/RLS cho tới tận khi lên staging/production.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Bảo vệ dữ liệu đa người thuê ở cấp độ cơ sở dữ liệu; luồng kiểm thử bảo mật local phản ánh sát thực tế production.
- **Đánh đổi:** Thiết lập môi trường local cần chạy kèm Local JWKS Issuer và khởi tạo tài khoản DB non-superuser + migration RLS ngay từ Phase 4.
