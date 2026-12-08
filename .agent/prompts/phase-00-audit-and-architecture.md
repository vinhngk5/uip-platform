# PROMPT GIAO VIỆC: PHASE 0 – KIỂM TOÁN REPOSITORY & NỀN TẢNG KIẾN TRÚC

Hãy thực hiện **PHASE 0** của dự án Universal Integration Platform (UIP) theo đúng quy trình trong `.agent/rules/04-workflow-and-phase-gates.md` và kỹ năng `.agent/skills/phase-execution/SKILL.md`, `.agent/skills/obsei-engine-integration/SKILL.md`.

## Nhiệm vụ cụ thể của Phase 0
1. **Kiểm toán Repository thực tế:**
   - Liệt kê toàn bộ cây thư mục hiện tại, kiểm tra xem đây là Greenfield workspace hay đã có code/Docker/tests sẵn.
   - Đề xuất cấu trúc `uv` workspace monorepo chi tiết trong `pyproject.toml` gốc (chỉ tạo khung `pyproject.toml` tối thiểu để cài thử `obsei` và công cụ lint/test nếu được phép, **chưa viết mã nguồn nghiệp vụ của Phase 1+**).
2. **Kiểm chứng trực tiếp gói `obsei` (`>=1.1.0,<2.0.0`):**
   - Dùng `uv` kiểm tra hoặc cài đặt gói `obsei` thực tế (nếu môi trường sandbox chặn mạng, ghi nhận trung thực vào mục `Cần hạ tầng bên ngoài` và kiểm tra gói đã cache/local nếu có, tuyệt đối không bịa API).
   - Inspect cấu trúc package, CLI commands (`obsei --help`, `init`, `try`, `run`, `add`, `serve`, `doctor`), cấu hình `obsei.yaml`, cơ chế `OBSEI_DB_KEY` và `OBSEI_EGRESS_MODE` của Encrypted DuckDB.
3. **Hoàn thiện Bộ Tài Liệu Kiến Trúc & ADR bằng Tiếng Việt:**
   - Điền nội dung thực tế, chi tiết và sơ đồ Mermaid Tiếng Việt vào:
     - `docs/architecture/tong-quan.md` (System Context Diagram)
     - `docs/architecture/kien-truc-he-thong.md`
     - `docs/architecture/control-plane.md` & `data-plane.md`
     - `docs/architecture/so-do-thanh-phan.md` (Component Diagram)
     - `docs/architecture/luong-du-lieu.md` (Data Flow & Execution Sequence Diagram)
     - `docs/architecture/trien-khai.md` (Docker Deployment Diagram)
     - `docs/design/domain-model.md` (Domain Model Diagram + quan hệ `ConnectorDefinition` / `Connection` / `ConnectorInstance`)
     - `docs/design/plugin-system.md` (Plugin Lifecycle 8 trạng thái)
     - `docs/decisions/ADR-001` đến `ADR-008`
4. **Nghiệm thu & Hard Stop:**
   - Viết báo cáo `docs/reports/phase-00-report.md` theo đúng 5 nhãn trạng thái.
   - Cập nhật `.agent/state/PHASE_TRACKER.md` thành `AWAITING_REVIEW` và dừng lại chờ người dùng phê duyệt trước khi bước vào Phase 1.
