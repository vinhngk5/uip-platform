# ADR-004: Cô Lập Runtime Docker & Giới Hạn Quyền Thực Thi

- **Trạng thái:** Đã chấp nhận (Phase 0, sẽ triển khai thực tế tại Phase 5 & Phase 8)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Mã nguồn của plugin kết nối ngoài và Obsei 1.x xử lý dữ liệu không tin cậy từ nhiều nguồn, có thể tiêu tốn bộ nhớ/CPU lớn, gặp sự cố C-extension hoặc chứa lỗ hổng từ thư viện bên thứ ba. Ngoài ra, thao tác `verify_connection` và `discover_schema` cũng phải gọi tới mã connector và mở kết nối mạng ra ngoài.

## 2. Quyết định

1. **Tách quyền Docker sang `RuntimeManager`:** Tiến trình FastAPI công khai của Control Plane tuyệt đối **không** mount `/var/run/docker.sock`. Chỉ `RuntimeManager` (thuộc Data Plane tin cậy) mới được khởi tạo container runtime.
2. **Allowlist Image + SHA-256 Digest:** `RuntimeManager` chỉ chạy image nằm trong danh sách được phê duyệt kèm SHA-256 digest cố định; không chấp nhận image/tag tùy ý.
3. **Hardening Container & Cách ly DB:** Container runtime chạy bằng user `non-root`, bật `read_only: true` cho root filesystem, giới hạn CPU/RAM, không giữ thông tin đăng nhập PostgreSQL của Control Plane.
4. **Ephemeral Diagnostic Task:** Mọi lệnh `verify_connection` và `discover_schema` từ UI/API đều được Control Plane đẩy qua Data Plane thành tác vụ chẩn đoán ngắn hạn (timeout 15–30s) chạy trong môi trường cô lập.

## 3. Phương án Đã Cân nhắc

- **Chạy `verify_connection` trực tiếp trong FastAPI Control Plane để phản hồi đồng bộ tức thì:** Bị loại vì mở lỗ hổng SSRF, thực thi mã plugin không tin cậy ngay trong tiến trình quản trị và có thể làm treo worker web.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Cách ly triệt để bán kính nổ (*blast radius*) nếu runtime bị sập hoặc bị khai thác; bảo vệ tuyệt đối Control Plane và PostgreSQL trung tâm.
- **Đánh đổi:** Thao tác `verify_connection` chuyển sang bất đồng bộ ngắn (`202 Accepted` + polling/trạng thái) và có thêm độ trễ khởi tạo container hoặc worker cô lập.
