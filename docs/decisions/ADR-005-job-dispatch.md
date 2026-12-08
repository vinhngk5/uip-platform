# ADR-005: Điều Phối Job Tin Cậy Với Transactional Outbox & Celery/Redis

- **Trạng thái:** Đã chấp nhận (Phase 0, sẽ triển khai thực tế tại Phase 5)
- **Ngày:** 2026-12-08

## 1. Bối cảnh

Nếu Control Plane ghi `ExecutionJob` vào PostgreSQL rồi gọi trực tiếp Celery/Redis để đẩy task:
- Khi Redis lỗi hoặc mạng chập chờn sau khi DB commit, job bị "mồ côi" ở trạng thái `CREATED` mãi mãi.
- Nếu đẩy task trước khi DB commit, worker có thể nhận task khi bản ghi `ExecutionJob` chưa tồn tại trong PostgreSQL.
- Ngoài ra, Celery result backend không phù hợp làm kho lưu trữ lịch sử lâu dài và kiểm toán đa người thuê có RLS.

## 2. Quyết định

1. **PostgreSQL là kho trạng thái chuẩn (Authoritative State Store):** Mọi thông tin `ExecutionJob`, `ExecutionAttempt`, `pipeline_version` được ghim cứng và trạng thái cuối cùng đều lưu tại PostgreSQL.
2. **Mẫu Transactional Outbox:** Control Plane ghi `ExecutionJob` và `OutboxEvent` trong **cùng một giao dịch PostgreSQL**.
3. **Outbox Relay -> Redis / Celery:** Tiến trình `Outbox Relay` đọc các sự kiện chưa phát hành bằng `FOR UPDATE SKIP LOCKED`, đẩy task vào Redis/Celery và đánh dấu đã phát hành.
4. **Cơ chế tin cậy:** Áp dụng `idempotency_key`, phân loại lỗi tạm thời/vĩnh viễn, thử lại theo *exponential backoff + jitter*, giới hạn đồng thời theo Tenant và *Dead-Letter Queue (DLQ)*.

## 3. Phương án Đã Cân nhắc

- **Đẩy trực tiếp Celery từ FastAPI endpoint (Dual-write):** Bị loại vì dễ mất đồng bộ trạng thái giữa PostgreSQL và Redis khi xảy ra sự cố cục bộ.
- **Sử dụng Apache Kafka ngay từ đầu:** Bị loại theo Non-goals vì chi phí hạ tầng lớn không tương xứng với quy mô khởi đầu khi PostgreSQL Outbox + Redis/Celery đã giải quyết trọn vẹn.

## 4. Hệ quả & Đánh đổi

- **Ưu điểm:** Không mất job khi Redis gián đoạn; tránh gọi mạng bên ngoài trong transaction DB; lịch sử job tuân thủ RLS và Audit dễ dàng.
- **Đánh đổi:** Tăng độ trễ phát hành job từ vài trăm mili-giây đến vài giây tùy chu kỳ polling/listen của Outbox Relay.
