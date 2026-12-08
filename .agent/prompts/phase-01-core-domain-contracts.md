# PROMPT GIAO VIỆC: PHASE 1 – CORE (`uip-core`)

**Điều kiện tiên quyết:** Kiểm tra `.agent/state/PHASE_TRACKER.md` đảm bảo Phase 0 đã có trạng thái `APPROVED` (hoặc được người dùng xác nhận chuyển tiếp).

Hãy thực hiện **PHASE 1** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 3, Part 4.2–4.3, Part 6, Part 7, Part 10, Part 20.1, Part 20.4):

## Phạm vi triển khai
1. Thiết lập `pyproject.toml` workspace root (nếu chưa hoàn thiện) và package `packages/uip-core/` với **chỉ `pydantic>=2.0`** trong dependencies.
2. Triển khai trong `uip-core`:
   - Toàn bộ Domain Entities (`Tenant`, `Workspace`, `User`, `Role`, `Permission`, `Plugin`, `PluginVersion`, `ConnectorDefinition`, `Connection`, `ConnectorInstance`, `SecretReference`, `PipelineDefinition`, `ExecutionEngine`, `Runtime`, `Worker`, `ExecutionJob`, `ExecutionAttempt`, `IntegrationRecord`, `AuditEvent`).
   - Contracts: `SourceConnector`, `SinkConnector`, `EngineAdapter`, `SecretProvider`, `TransformationStep`, `Router`.
   - `ConnectorCapability` enum và cơ chế capability negotiation.
   - `PluginManifest` schema + State Machines tường minh (`PluginState` 8 trạng thái, `PipelineState` 6 trạng thái, `JobState` 7 trạng thái).
   - Hệ thống Exception chuẩn hóa có `error_code` (Tiếng Anh) và `message` (Tiếng Việt).
3. Viết Unit Tests cho toàn bộ contracts, validation, state transitions và **Architecture Tests** (`tests/architecture/`) chứng minh `uip-core` không import FastAPI, Obsei, Docker, SQLAlchemy, Celery, Redis.
4. Chạy `pytest`, `ruff`, `mypy`/`pyright`; cập nhật `docs/design/domain-model.md`, `docs/design/core-contracts.md`; tạo `docs/reports/phase-01-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
