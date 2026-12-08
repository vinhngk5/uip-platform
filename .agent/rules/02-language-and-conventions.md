---
trigger: always_on
description: Quy chuẩn bắt buộc về Tiếng Việt cho UI, lỗi API, tài liệu, docstrings, sơ đồ Mermaid và chất lượng code.
---

# Quy Tắc 02: Ngôn Ngữ Tiếng Việt & Quy Chuẩn Mã Nguồn

## 1. Phạm vi ngôn ngữ bắt buộc

| Thành phần | Ngôn ngữ | Ghi chú |
|---|---|---|
| Giao diện Web (Frontend) | **100% Tiếng Việt** | Toàn bộ nhãn, menu, tiêu đề bảng, nút bấm, placeholder, tooltip, trạng thái, thông báo lỗi/thành công. |
| Thông báo lỗi API (`message` / `detail`) | **Tiếng Việt** | Viết rõ nguyên nhân và gợi ý khắc phục, không tiết lộ stack trace hay secrets. |
| Mã lỗi máy đọc (`error_code`) | **Tiếng Anh IN HOA** | Ví dụ: `TENANT_ACCESS_DENIED`, `PLUGIN_NOT_APPROVED`, `INVALID_CONNECTOR_CONFIG`. |
| Định danh lập trình | **Tiếng Anh** | Tên package, module, class, method, function, variable, enum key, REST path (`/api/v1/...`), cột DB. |
| Tài liệu (`docs/`, `README.md`, `docs/reports/`) | **100% Tiếng Việt** | Có thể giữ kèm thuật ngữ Tiếng Anh chuẩn trong ngoặc ở lần đầu giải thích (ví dụ: *Hộp thư đi giao dịch (Transactional Outbox)*). |
| Sơ đồ Mermaid | **Tiếng Việt** | Nhãn node, luồng, chú thích bằng Tiếng Việt; tránh ký tự HTML hoặc ngoặc chưa bọc dấu ngoặc kép `id["Nhãn (chi tiết)"]`. |
| Comments & Docstrings | **Tiếng Việt** | Giải thích **tại sao (why)**, không lặp lại hiển nhiên dòng code đang làm gì. |

## 2. Mẫu Docstring Tiếng Việt chuẩn cho Public API & Class phức tạp

Mọi hàm public, interface trong Core/SDK, service và class phức tạp phải có docstring theo cấu trúc:

```python
def validate_and_register_plugin(manifest: PluginManifest, artifact_sha256: str) -> PluginVersion:
    """Xác thực manifest và đăng ký phiên bản plugin mới vào Registry.

    Mục đích:
        Kiểm tra tính hợp lệ của manifest, đối chiếu mã băm SHA-256 và tạo bản ghi
        phiên bản plugin ở trạng thái VALIDATED trước khi quản trị viên phê duyệt.

    Tham số:
        manifest: Đối tượng manifest đã được parse từ gói wheel của plugin.
        artifact_sha256: Chuỗi băm SHA-256 của tệp artifact để kiểm tra toàn vẹn.

    Giá trị trả về:
        Thực thể PluginVersion mới được khởi tạo ở trạng thái VALIDATED.

    Ngoại lệ:
        PluginValidationError: Phát sinh khi manifest sai cấu trúc hoặc không tương thích api_version.
        IntegrityVerificationError: Phát sinh khi mã băm artifact không khớp hoặc rỗng.

    Lưu ý:
        Hàm này KHÔNG tự động phê duyệt hay kích hoạt plugin. Quá trình phê duyệt
        phải do Platform Admin thực hiện riêng biệt.
    """
```

## 3. Quy chuẩn Chất lượng Mã nguồn

- Tuân thủ **SOLID**, ưu tiên Composition hơn Inheritance.
- Không trùng lặp logic (extract shared helper khi có >= 2 đoạn giống nhau).
- Hàm nhỏ, đơn nhiệm, ít tầng lồng nhau (dùng early return).
- Chạy **Ruff** (lint + format) và **Mypy/Pyright** (strict typing) trước mọi lần kết thúc task.
- Không bao giờ để sót mật khẩu, API key, token mẫu có dạng thật hoặc đường dẫn tuyệt đối cá nhân trong code/config mẫu.
