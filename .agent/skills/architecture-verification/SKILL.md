---
name: architecture-verification
description: >-
  Hướng dẫn viết và chạy Architecture Tests (kiểm tra ranh giới import của uip-core, plugins, control-plane),
  kiểm thử cô lập Multi-tenant PostgreSQL RLS và kiểm tra bảo mật tĩnh. Kích hoạt từ Phase 1 trở đi.
---

# Kỹ Năng: Kiểm Chứng Kiến Trúc & Cô Lập Đa Người Thuê (Multi-Tenancy)

## 1. Architecture Tests tự động (`tests/architecture/`)

Sử dụng phân tích AST Python (hoặc `import-linter` nếu đã cấu hình trong `pyproject.toml`) để kiểm chứng tự động các luật sau trong `pytest`:

1. **`uip_core` Independence Test:**
   - Quét toàn bộ file `.py` trong `packages/uip-core/src/`.
   - Thất bại ngay nếu phát hiện import `fastapi`, `starlette`, `sqlalchemy`, `alembic`, `celery`, `redis`, `docker`, `obsei`, `duckdb`, `httpx`, `requests`, `control_plane`, `data_plane`.
2. **Plugin / Connector Isolation Test:**
   - Các gói trong `plugins/*` và `packages/uip-plugin-sdk` không được import `control_plane`, `data_plane`, hay `uip_engine_obsei`.
3. **Engine Isolation Test:**
   - `uip-engine-obsei` không được import `control_plane` (FastAPI/ORM).
4. **Control Plane Layering Test:**
   - Các module trong `control_plane/api/` không import trực tiếp `obsei` hoặc `docker`.

## 2. Kiểm thử cô lập Multi-tenant & RLS (Phase 4 & Phase 6)

Bắt buộc có kịch bản test xác minh:
- Tạo **Tenant A** và **Tenant B** với kết nối, pipeline, job và secret reference riêng.
- Thực hiện truy vấn bằng tài khoản DB **non-superuser** với context của Tenant A:
  - Không thể liệt kê hoặc lấy chi tiết tài nguyên của Tenant B qua REST API (403/404 theo chuẩn bảo mật không lộ thông tin).
  - Thử truy vấn SQL trực tiếp xuống repository/session khi đặt `app.current_tenant_id = tenant_a`: **PostgreSQL RLS** tự động trả về 0 dòng của Tenant B.
- Kiểm tra API không bao giờ trả về giá trị thô của secret trong response JSON hoặc log JSON.
