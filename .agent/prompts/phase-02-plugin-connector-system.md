# PROMPT GIAO VIỆC: PHASE 2 – HỆ THỐNG PLUGIN & CONNECTOR

**Điều kiện tiên quyết:** Phase 1 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 2** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 4, Part 5, Part 20.2) và kỹ năng `.agent/skills/plugin-and-connector-dev/SKILL.md`:

## Phạm vi triển khai
1. Triển khai `packages/uip-plugin-sdk/` cung cấp helper phát triển plugin, base schema validation, và bộ kiểm thử hợp đồng dùng chung `ConnectorContractTestSuite`.
2. Triển khai cơ chế Plugin Discovery qua Python entry points (`uip.plugins`), kiểm tra phiên bản, kiểm tra manifest, Connector Registry, quản lý `ConnectorDefinition` / `Connection` / `ConnectorInstance`, và kiểm tra kết nối/sức khỏe.
3. Triển khai plugin khởi đầu trong `plugins/uip-plugin-builtin-core/` (đóng gói wheel độc lập, không sửa `uip-core`):
   - **Inputs:** CSV, JSON/JSONL, Generic REST API (có chống SSRF), SQL Database (nếu thực tế/phù hợp qua SQLite/PostgreSQL test).
   - **Outputs:** JSONL, Webhook (có chống SSRF & idempotency header), SQL Database (nếu thực tế/phù hợp).
4. Mọi connector đều phải vượt qua `ConnectorContractTestSuite` và Architecture Test (không import `control_plane`/`data_plane`/`uip_engine_obsei`).
5. Cập nhật `docs/design/plugin-system.md`, `docs/design/connector-system.md`, `docs/development/phat-trien-plugin.md`, `docs/development/phat-trien-connector.md`; lập `docs/reports/phase-02-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
