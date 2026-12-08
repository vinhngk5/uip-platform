# Hướng Dẫn Xử Lý Sự Cố (Troubleshooting)

> **Trạng thái:** Khung khởi tạo (Sẽ được bổ sung trong **Phase 5 – Phase 8**).

## 1. Sự cố Job bị kẹt ở `QUEUED` hoặc `RETRYING`
<!-- Kiểm tra Outbox Relay, Celery worker, Redis -->

## 2. Sự cố Khóa File DuckDB trong Obsei Runtime
<!-- Kiểm tra nguyên tắc single-writer và thư mục runtime_data_dir -->

## 3. Sự cố Phân quyền Tenant / RLS
<!-- Kiểm tra non-superuser DB role và app.current_tenant_id -->
