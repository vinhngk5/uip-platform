# Universal Integration Platform (UIP)

**Universal Integration Platform (UIP)** là nền tảng tích hợp cấp độ sản xuất (Level 3 Integration Platform), hỗ trợ kết nối đa nguồn dữ liệu, hệ thống plugin có phiên bản, nhiều engine thực thi (khởi đầu với **Obsei 1.x**), quản trị tập trung, cô lập runtime qua Docker, đa người thuê (multi-tenancy), thực thi tác vụ phân tán và tích hợp với ứng dụng bên ngoài qua REST API và Python SDK.

> [!NOTE]
> Repository hiện đang ở giai đoạn **khởi tạo không gian làm việc cho Coding Agent** (trước Phase 0). Toàn bộ mã nguồn sẽ được triển khai tăng dần theo từng Phase có cổng nghiệm thu chặt chẽ.

---

## Kiến trúc tổng quan (Định hướng mục tiêu)

```text
                 ỨNG DỤNG BÊN NGOÀI / GIAO DIỆN QUẢN TRỊ
                                   |
                         REST API / Python SDK
                                   |
                                   v
                      +-------------------------+
                      |      CONTROL PLANE      |
                      |  Modular Monolith       |
                      |  (FastAPI + PG + RLS)   |
                      +-------------------------+
                                   |
                          Transactional Outbox
                                   |
                                   v
                            Redis / Celery
                                   |
                                   v
                      +-------------------------+
                      |       DATA PLANE        |
                      |  Worker & Runtime Mgr   |
                      |  (Docker Isolated)      |
                      +-------------------------+
                                   |
                +------------------+------------------+
                |                                     |
                v                                     v
      Obsei 1.x Runtime                      Future Engine Runtime
      (Encrypted DuckDB cô lập)              (Mở rộng không sửa Core)
```

---

## Cấu trúc không gian làm việc hiện tại

- `AGENTS.md`: Bộ quy tắc gốc cho AI Coding Agent (Antigravity trên VS Code).
- `.agent/`: Hệ thống điều phối ngữ cảnh cho Agent:
  - `.agent/rules/`: Các quy tắc bất biến về kiến trúc, ngôn ngữ Tiếng Việt, bảo mật và quy trình Phase.
  - `.agent/skills/`: Các runbook chuyên sâu theo từng mảng kỹ thuật.
  - `.agent/specs/UIP_MASTER_SPEC.md`: Tài liệu đặc tả kiến trúc & triển khai đầy đủ (26 phần).
  - `.agent/prompts/`: Master Kickoff Prompt và prompt chi tiết từ Phase 0 đến Phase 8.
  - `.agent/state/`: Theo dõi tiến độ (`PHASE_TRACKER.md`) và nhật ký quyết định (`DECISION_LOG.md`).
- `docs/`: Hệ thống tài liệu kỹ thuật hoàn toàn bằng Tiếng Việt:
  - `docs/architecture/`: Kiến trúc tổng thể, Control Plane, Data Plane, luồng dữ liệu, triển khai.
  - `docs/design/`: Domain model, Core contracts, Plugin, Connector, Engine, Runtime, Multi-tenancy, Job, Security.
  - `docs/development/`: Hướng dẫn bắt đầu, phát triển plugin/connector/engine, viết test, chuẩn code.
  - `docs/operations/`: Triển khai Docker, cấu hình, secrets, giám sát, xử lý sự cố, sao lưu & phục hồi.
  - `docs/decisions/`: Nhật ký quyết định kiến trúc (ADR-001 đến ADR-008).
  - `docs/reports/`: Báo cáo nghiệm thu sau mỗi Phase.

---

## Bắt đầu giao việc cho Coding Agent

1. Mở workspace `/home/vinhnguyen/Workspace/Project/pm01` trong VS Code với **Antigravity**.
2. Sử dụng nội dung tại `.agent/prompts/00-MASTER-KICKOFF-PROMPT.md` để khởi chạy Agent bắt đầu từ **Phase 0**.
3. Sau mỗi Phase, kiểm tra báo cáo tại `docs/reports/phase-0X-report.md` và `.agent/state/PHASE_TRACKER.md` trước khi cho phép chuyển sang Phase tiếp theo.
