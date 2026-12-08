---
trigger: always_on
description: Quy trình thực thi 11 bước cho mỗi Phase, quy tắc trung thực báo cáo và Hard Phase Gate.
---

# Quy Tắc 04: Quy Trình Thực Thi & Cổng Nghiệm Thu Phase Gate

## 1. Quy trình 11 bước bắt buộc trong mọi Phase

Khi thực hiện bất kỳ Phase nào (từ Phase 0 đến Phase 8), Agent phải tuần tự đi qua 11 bước:

1. **Phân tích yêu cầu** của Phase từ `.agent/specs/UIP_MASTER_SPEC.md` và `.agent/prompts/phase-0X-*.md`.
2. **Kiểm tra trạng thái thực tế** của mã nguồn, dependency (`pyproject.toml`, `uv.lock`, gói đã cài) và tài liệu hiện có.
3. **Xác định chính xác** các package/module bị ảnh hưởng.
4. **Mô tả ngắn gọn kế hoạch thay đổi** trước khi sửa nhiều file.
5. **Triển khai mã nguồn** tuân thủ đúng ranh giới kiến trúc và chuẩn Tiếng Việt.
6. **Viết bài kiểm thử** (Unit tests, Contract tests, Architecture tests, Integration/Security tests tùy theo Phase).
7. **Chạy toàn bộ tests thực tế** bằng `pytest` và đọc kỹ kết quả.
8. **Chạy phân tích tĩnh** (`ruff check`, `ruff format --check`, `mypy` hoặc `pyright`).
9. **Khắc phục triệt để** mọi lỗi kiểm thử hoặc phân tích tĩnh; tuyệt đối không bỏ qua hoặc xóa test để cho qua.
10. **Cập nhật tài liệu Tiếng Việt** tương ứng trong `docs/` (kèm sơ đồ Mermaid nếu có thay đổi kiến trúc/luồng).
11. **Lập báo cáo nghiệm thu** tại `docs/reports/phase-0X-report.md` và cập nhật `.agent/state/PHASE_TRACKER.md`.

## 2. Quy tắc trung thực khi báo cáo (Zero Hallucination Policy)

- **Tuyệt đối không báo cáo test pass hoặc tính năng hoàn tất nếu chưa trực tiếp chạy lệnh kiểm chứng sau lần chỉnh sửa cuối cùng.**
- Mọi báo cáo Phase (`docs/reports/phase-0X-report.md`) và tin nhắn trả lời người dùng **bắt buộc** phân loại từng đầu mục theo đúng 5 nhãn sau:
  1. `Đã triển khai` — Code đã viết hoàn chỉnh trong repository.
  2. `Đã kiểm thử` — Đã chạy test thật và pass sau lần sửa cuối (kèm tên lệnh & số test pass/fail).
  3. `Đang sử dụng mock` — Đang dùng mock/fake thay cho dịch vụ ngoài (nêu rõ cái gì đang mock).
  4. `Chưa triển khai` — Hạng mục thuộc phạm vi Phase sau hoặc chưa làm.
  5. `Cần hạ tầng bên ngoài` — Hạng mục cần PostgreSQL/Redis/Docker/OIDC/MinIO thật ngoài môi trường sandbox.

## 3. Hard Phase Gate (Cổng dừng kiểm duyệt)

- **Mỗi phiên làm việc chỉ thực hiện tối đa 1 Phase** (trừ khi người dùng ra lệnh gộp tường minh).
- Khi đã hoàn thành đủ Acceptance Criteria của Phase hiện tại, lập xong `docs/reports/phase-0X-report.md` và cập nhật `.agent/state/PHASE_TRACKER.md` sang trạng thái `AWAITING_REVIEW`:
  - **DỪNG LẠI**, trình bày tóm tắt kết quả theo 5 nhãn trạng thái trên, liệt kê các lệnh đã chạy kiểm chứng, và **chờ người dùng phê duyệt** trước khi bắt đầu Phase kế tiếp.
- Các quyết định kỹ thuật nhỏ hoặc giả định lựa chọn đơn giản nhất phải được ghi vào `.agent/state/DECISION_LOG.md` và file ADR liên quan trong `docs/decisions/`.
