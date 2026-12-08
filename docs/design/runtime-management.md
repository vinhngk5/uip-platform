# Thiết Kế Quản Lý Runtime (Runtime Management)

> **Trạng thái:** Đã triển khai và kiểm chứng tại **Phase 5** (`uip_data_plane.runtime_manager`).

## 1. Kiến trúc `RuntimeManager` & Allowlist Image/Digest

`RuntimeManager` thuộc Data Plane là thành phần tin cậy duy nhất giao tiếp với Docker Engine (`DockerRuntimeBackend`), tách biệt hoàn toàn khỏi tiến trình API công khai của Control Plane:

1. **Xác thực Allowlist Image + SHA-256 Digest:**
   - Kiểm tra `Runtime.is_approved == True` và `image_digest` đúng định dạng `^sha256:[0-9a-f]{64}$`.
   - Đối chiếu với tập `approved_digests` nếu được cấu hình; từ chối ngay với mã lỗi `RUNTIME_IMAGE_NOT_APPROVED`.
2. **Chặn Tuyệt đối Thông tin Đăng nhập DB Control Plane:**
   - `validate_environment_isolation()` chặn mọi khóa/giá trị môi trường chứa `UIP_DATABASE_URL`, `DATABASE_URL`, `POSTGRES_*`, `CONTROL_PLANE_DB_*`, hoặc chuỗi kết nối `postgresql://`, `postgresql+asyncpg://`, `postgresql+psycopg://` với mã lỗi `FORBIDDEN_RUNTIME_CREDENTIAL`.

---

## 2. Chính sách Cô lập Container

Mọi `RuntimeContainerSpec` tạo bởi `RuntimeManager.build_container_spec()` đều bắt buộc áp dụng container hardening:

- **Người dùng không đặc quyền:** `user="10001:10001"` (non-root).
- **Hệ thống tệp chỉ đọc:** `read_only=True`, kết hợp `tmpfs={"/tmp": "rw,noexec,nosuid,size=64m"}`.
- **Giới hạn tài nguyên:** `nano_cpus = int(cpu_limit * 1_000_000_000)` và `mem_limit = f"{memory_limit_mb}m"`.
- **Giảm quyền Linux & Chặn leo thang:** `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`.
- **Cô lập mạng & Socket:** Cấm tuyệt đối `network_mode="host"` (`FORBIDDEN_RUNTIME_NETWORK`) và không bao giờ mount `/var/run/docker.sock`.
- **Lệnh thực thi an toàn:** Chỉ chấp nhận `command` dạng `list[str]` (argv list), tuyệt đối không chạy shell string.

---

## 3. Cô lập Kho Lưu trữ Encrypted DuckDB của Obsei 1.x

- Mỗi `ExecutionAttempt` được cấp một thư mục dữ liệu riêng (`<runtime_base_dir>/<job_id>/<attempt_id>`), ánh xạ vào `/var/lib/uip/runtime` bên trong container.
- `OBSEI_DB_KEY` (>= 16 ký tự) được phân giải động từ `SecretProvider`; `OBSEI_EGRESS_MODE` mặc định là `"air_gapped"`.
- Sau khi hoàn tất tác vụ hoặc khi timeout/dừng êm (`container.stop(timeout=5)`), `RuntimeManager.cleanup_execution_dir()` dọn sạch thư mục tạm.
