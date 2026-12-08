# PROMPT GIAO VIỆC: PHASE 6 – BẢO MẬT NÂNG CAO & KHẢ NĂNG QUAN SÁT (OBSERVABILITY)

**Điều kiện tiên quyết:** Phase 5 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 6** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 12, Part 16, Part 17, Part 20.5):

## Phạm vi triển khai
1. **Quản lý Secrets & Toàn vẹn Plugin:**
   - Triển khai `EnvSecretProvider` (local dev), `DockerSecretsProvider` (container), và điểm mở rộng cho Vault/KMS.
   - Hoàn thiện luồng phê duyệt plugin bởi Platform Admin, kiểm tra SHA-256 artifact, kiểm tra tương thích phụ thuộc và từ chối tuyệt đối mọi plugin chưa `APPROVED`/`ENABLED`.
2. **Hardening Bảo mật:**
   - Áp dụng đầy đủ bộ kiểm tra chống SSRF (chặn loopback, link-local metadata, RFC1918), chống Path Traversal, API rate limiting, request size limits, ẩn dữ liệu nhạy cảm khỏi logs và API responses.
3. **Observability & Audit:**
   - Structured JSON logging gắn `request_id`, `trace_id`, `tenant_id`, `workspace_id`, `job_id`, `runtime_id`, `plugin_id`, `connector_id`.
   - Prometheus metrics đầy đủ cho Jobs, Workers, Connectors, Runtimes.
   - OpenTelemetry tracing xuyên suốt API -> Outbox -> Celery -> Worker -> RuntimeManager -> Obsei -> Connector.
   - Audit logging đầy đủ cho 10 nhóm sự kiện nhạy cảm.
4. Viết Security & Observability Tests; cập nhật `docs/design/security.md`, `docs/operations/secrets.md`, `docs/operations/monitoring.md`; lập `docs/reports/phase-06-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
