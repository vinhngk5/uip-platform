---
name: phase-execution
description: >-
  Runbook thực thi chuẩn cho từng Phase (Phase 0 đến Phase 8) của dự án Universal Integration Platform (UIP).
  Kích hoạt kỹ năng này mỗi khi bắt đầu một Phase mới, lập báo cáo nghiệm thu phase-0X-report.md, hoặc kiểm tra Acceptance Criteria trước Hard Phase Gate.
---

# Kỹ Năng: Thực Thi & Nghiệm Thu Phase (Phase Execution Runbook)

## Khi nào sử dụng
Sử dụng kỹ năng này khi bắt đầu thực hiện một Phase trong `.agent/prompts/phase-0X-*.md` hoặc chuẩn bị nghiệm thu cuối Phase.

## Các bước thực hiện

1. **Đọc trạng thái hiện hành:**
   - Đọc `.agent/state/PHASE_TRACKER.md` để xác định Phase hiện tại và đảm bảo Phase liền trước đã ở trạng thái `APPROVED` (ngoại trừ Phase 0).
   - Đọc `.agent/state/DECISION_LOG.md` để nắm các giả định kiến trúc đã chốt.
   - Đọc file prompt riêng của Phase tại `.agent/prompts/phase-0X-*.md`.

2. **Kiểm tra môi trường & mã nguồn thực tế:**
   - Liệt kê cấu trúc workspace hiện tại.
   - Kiểm tra `pyproject.toml`, `uv.lock`, trạng thái test hiện tại (`uv run pytest`).

3. **Triển khai & Kiểm chứng:**
   - Thực hiện triển khai đúng phạm vi của Phase, không mở rộng tràn sang Phase sau.
   - Viết test song song với code.
   - Chạy đầy đủ:
     - `uv run pytest`
     - `uv run ruff check .`
     - `uv run ruff format --check .`
     - `uv run mypy` (hoặc `pyright` theo cấu hình đã chọn).

4. **Cập nhật tài liệu & Báo cáo nghiệm thu:**
   - Cập nhật các file liên quan trong `docs/` bằng Tiếng Việt.
   - Tạo báo cáo `docs/reports/phase-0X-report.md` theo mẫu:
     - Tóm tắt mục tiêu Phase
     - Bảng kiểm Acceptance Criteria (kèm bằng chứng thực tế)
     - Phân loại 5 trạng thái (`Đã triển khai`, `Đã kiểm thử`, `Đang sử dụng mock`, `Chưa triển khai`, `Cần hạ tầng bên ngoài`)
     - Kết quả lệnh kiểm thử & static analysis thực tế (copy nguyên văn tóm tắt output)
     - Giả định & Rủi ro còn tồn đọng
   - Cập nhật `.agent/state/PHASE_TRACKER.md` thành `AWAITING_REVIEW`.

5. **Thực thi Hard Stop:**
   - Trình bày báo cáo cho người dùng và dừng lại chờ xác nhận chuyển Phase.
