# ADR-002: Hệ Thống Plugin Đóng Gói Wheel & Vòng Đời 8 Trạng Thái

- **Trạng thái:** Đã chấp nhận (Phase 0, sẽ kiểm chứng thực thi tại Phase 2)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

UIP cần cho phép bổ sung các đầu nối (Input/Output connectors) mới mà không phải sửa đổi mã nguồn lõi `uip-core`. Tuy nhiên, việc cho phép tải lên và thực thi tự động các gói Python tùy ý trong tiến trình Control Plane tạo ra rủi ro thực thi mã từ xa (RCE) và xung đột thư viện nghiêm trọng.

## 2. Quyết định

1. **Đóng gói chuẩn Python Wheel + Entry Points:** Mỗi plugin là một gói độc lập có khai báo `[project.entry-points."uip.plugins"]`, chứa `PluginManifest` (được Pydantic v2 validate), JSON Schema cấu hình, tài liệu Tiếng Việt và bộ kiểm thử `ConnectorContractTestSuite`.
2. **Máy trạng thái 8 bước nghiêm ngặt:** `DISCOVERED -> VALIDATED -> APPROVED -> INSTALLED -> ENABLED -> DISABLED -> DEPRECATED -> REMOVED`. Tách riêng bước `APPROVED` (Platform Admin duyệt bảo mật), `INSTALLED` (đóng gói vào runtime image allowlist) và `ENABLED` (mở cho pipeline sử dụng).
3. **Toàn vẹn SHA-256 & Cô lập Registry:** Kiểm tra mã băm SHA-256 của artifact wheel lưu trên MinIO/S3; duy trì lớp adapter rõ ràng giữa UIP Plugin Registry và cơ chế mở rộng nội bộ của Obsei.

## 3. Phương án Đã Cân nhắc

- **Nạp động file `.py` / `.zip` vào `sys.path` của Control Plane:** Bị loại vì mất an toàn nghiêm trọng, không kiểm soát được dependency conflicts và vi phạm nguyên tắc cách ly Control Plane.
- **Dựng 1 Docker container image cho mỗi connector:** Bị loại vì gây bùng nổ số lượng image cần build/quét bảo mật và làm chậm quá trình khởi chạy pipeline đa đầu nối.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Bảo mật cao, kiểm soát được tính tương thích `api_version`, đảm bảo mọi connector đều đạt chuẩn hợp đồng trước khi kích hoạt.
- **Đánh đổi:** Thêm quy trình đóng gói wheel và build lại runtime image khi phê duyệt/cài đặt phiên bản plugin mới.
