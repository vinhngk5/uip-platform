# PROMPT GIAO VIỆC: PHASE 3 – ENGINE ABSTRACTION & OBSEI 1.x ADAPTER

**Điều kiện tiên quyết:** Phase 2 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 3** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 6, Part 14.1, Part 15) và kỹ năng `.agent/skills/obsei-engine-integration/SKILL.md`:

## Phạm vi triển khai
1. Triển khai Engine Registry, Capability Negotiation và Compatibility Matrix.
2. Triển khai `packages/uip-engine-obsei/`:
   - `ObseiEngineAdapter` tuân thủ `EngineAdapter` contract từ `uip-core`.
   - Trình ánh xạ `PipelineDefinition` -> cấu hình `obsei.yaml` / Obsei 1.x runtime spec dựa trên API thực tế đã kiểm chứng.
   - Trình ánh xạ tường minh `IntegrationRecord` <-> cấu trúc dữ liệu Obsei 1.x.
   - Quản lý thư mục dữ liệu riêng, file Encrypted DuckDB riêng, `OBSEI_DB_KEY`, pseudonym salt và `OBSEI_EGRESS_MODE` cho từng runtime (tuyệt đối đảm bảo single-writer).
   - Adapter kết nối UIP Plugin Registry với cơ chế đăng ký source/sink của Obsei mà không sửa mã nguồn Obsei.
3. Triển khai `MockEngineAdapter` đáp ứng đầy đủ `EngineAdapter` contract để chạy test không cần hạ tầng Obsei nặng và chứng minh kiến trúc đa engine không cần sửa `uip-core`.
4. Chạy Unit, Integration và Architecture tests; cập nhật `docs/design/engine-abstraction.md`, `docs/development/phat-trien-engine.md`; lập `docs/reports/phase-03-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
