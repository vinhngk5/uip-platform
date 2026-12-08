# ADR-006: Chiến Lược Lưu Trữ Đa Tầng & Cô Lập Encrypted DuckDB

- **Trạng thái:** Đã chấp nhận (Đã xác nhận ràng buộc vật lý trên `obsei==1.1.1` tại **Phase 0**)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Nền tảng UIP có các nhóm dữ liệu với tính chất rất khác nhau:
- Dữ liệu cấu hình đa người thuê, trạng thái job, outbox, audit cần tính nhất quán ACID và PostgreSQL Row-Level Security (RLS).
- Hàng đợi tác vụ phân tán cần độ trễ thấp.
- Gói wheel plugin và payload/tệp kích thước lớn không phù hợp lưu trong PostgreSQL.
- Bộ máy Obsei `1.1.1` sử dụng **Encrypted DuckDB** (`obsei/store/duckdb_store.py`) với chú thích thiết kế nguyên văn: *"Single-file DuckDB store, encrypted at rest by default. DuckDB allows one writer process."*

## 2. Quyết định

Áp dụng chiến lược lưu trữ đa tầng (**Polyglot Persistence có kiểm soát**):

1. **PostgreSQL 16+ (với RLS):** Kho lưu trữ chuẩn (Authoritative Store) cho `Tenant`, `Workspace`, `Plugin`, `ConnectorDefinition`, `Connection`, `ConnectorInstance`, `PipelineDefinition`, `ExecutionJob`, `ExecutionAttempt`, `OutboxEvent` và `AuditEvent`.
2. **Redis:** Message broker cho Celery và bộ nhớ đệm ngắn hạn (không dùng làm kho lưu trữ bền vững cho lịch sử job).
3. **MinIO / S3-compatible:** Lưu trữ gói wheel `.whl` của plugin, bản sao lưu và các tệp/payload lớn (tham chiếu qua `IntegrationRecord.artifact_ref`).
4. **Obsei Encrypted DuckDB (Single-Writer cô lập tuyệt đối):**
   - Mỗi phiên thực thi runtime (`ExecutionAttempt` / container) được cấp phát **một thư mục dữ liệu riêng** và **một tệp `.duckdb` riêng** (`StoreConfig.path`).
   - Khóa `OBSEI_DB_KEY` (>= 16 ký tự) và `OBSEI_PSEUDONYM_SALT` (>= 16 bytes) được cấp phát riêng qua `SecretProvider`.
   - **Cấm tuyệt đối** gắn mount cùng một tệp `.duckdb` writable cho nhiều worker hoặc container chạy song song.

## 3. Phương án Đã Cân nhắc

- **Dùng một tệp `obsei.duckdb` dùng chung cho nhiều worker Celery qua NFS/Docker volume:** Bị loại vì DuckDB khóa tệp ở mức single-writer, sẽ gây lỗi `IO Error` / hỏng dữ liệu hoặc tắc nghẽn nghiêm trọng khi chạy song song.
- **Lưu trực tiếp tệp `.whl` và payload nhiều MB vào cột `BYTEA` của PostgreSQL:** Bị loại vì gây phình to CSDL chính và ảnh hưởng hiệu năng sao lưu/RLS.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Tận dụng đúng thế mạnh của từng hệ lưu trữ; loại bỏ hoàn toàn nguy cơ hỏng file DuckDB trong môi trường thực thi phân tán; giữ `IntegrationRecord` nhẹ nhờ `artifact_ref`.
- **Đánh đổi:** Cần cơ chế dọn dẹp hoặc lưu trữ/sao lưu thư mục runtime DuckDB sau khi job hoàn thành ở `RuntimeManager` (Phase 5 & Phase 8).
