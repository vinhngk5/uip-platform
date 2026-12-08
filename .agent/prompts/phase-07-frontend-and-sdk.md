# PROMPT GIAO VIỆC: PHASE 7 – GIAO DIỆN QUẢN TRỊ (TIẾNG VIỆT) & PYTHON SDK

**Điều kiện tiên quyết:** Phase 6 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 7** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 9, Part 18.2):

## Phạm vi triển khai
1. **Administrative Web Console (`frontend/`):**
   - React + TypeScript + Vite (kiến trúc sạch tách API clients, UI components, pages, state management, auth, permission guards).
   - **100% nhãn, menu, thông báo, trạng thái và lỗi hiển thị bằng Tiếng Việt.**
   - Đủ 8 màn hình: Bảng điều khiển (Dashboard), Quản lý Tenant/Workspace/User/Role, Quản lý Plugin, Quản lý Connector & Connection, Quản lý Pipeline, Quản lý Runtime, Quản lý Job, Nhật ký Kiểm toán (Audit).
   - Đầy đủ trạng thái loading, empty, success, error; responsive và accessible; kiểm thử UI/build (`npm run build`, unit/component tests).
2. **Python SDK (`packages/uip-sdk/`):**
   - Package độc lập hoàn toàn với ORM nội bộ và Obsei.
   - Hỗ trợ `UIPClient(base_url=..., api_key=...)`, typed Pydantic requests/responses, pagination, idempotency, xử lý lỗi chuẩn theo `error_code` + `message` Tiếng Việt, kèm ví dụ tích hợp và test suite riêng.
3. Cập nhật `docs/development/bat-dau.md` và tài liệu liên quan; lập `docs/reports/phase-07-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW` và **DỪNG LẠI**.
