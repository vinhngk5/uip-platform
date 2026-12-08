---
description: Quy tắc kiến trúc, ngôn ngữ, bảo mật và quy trình theo Phase cho dự án Universal Integration Platform (UIP) - Level 3.
---

# AGENTS.md — Universal Integration Platform (UIP)

Tài liệu này là bộ quy tắc gốc bắt buộc đối với mọi AI Coding Agent (bao gồm **Antigravity trên VS Code**) khi làm việc trong repository **Universal Integration Platform (UIP)**.

## 1. Tài liệu nguồn bắt buộc đọc trước khi hành động

Trước khi viết mã nguồn hoặc chỉnh sửa cấu trúc, bạn **phải** đọc:
1. Toàn bộ quy tắc trong `.agent/rules/`:
   - `.agent/rules/01-architecture-boundaries.md`
   - `.agent/rules/02-language-and-conventions.md`
   - `.agent/rules/03-security-and-isolation.md`
   - `.agent/rules/04-workflow-and-phase-gates.md`
2. Đặc tả tổng thể (Source of Truth): `.agent/specs/UIP_MASTER_SPEC.md`
3. Trạng thái hiện tại & quyết định kỹ thuật: `.agent/state/PHASE_TRACKER.md` và `.agent/state/DECISION_LOG.md`
4. Kỹ năng chuyên sâu theo ngữ cảnh trong `.agent/skills/*/SKILL.md`

---

## 2. Yêu cầu ngôn ngữ bắt buộc (Tiếng Việt)

- **100% Tiếng Việt** cho: giao diện người dùng (UI labels, nút bấm, menu, thông báo, validation errors), thông báo lỗi API dành cho người dùng, toàn bộ tài liệu trong `docs/`, `README.md`, báo cáo nghiệm thu (`docs/reports/`), chú thích sơ đồ Mermaid, docstrings và comments trong mã nguồn.
- **Giữ Tiếng Anh** cho: tên định danh lập trình (`package`, `module`, `class`, `function`, `method`, `variable`), đường dẫn API (`/api/v1/...`), mã lỗi máy đọc (`error_code`), và các thuật ngữ chuyên ngành chuẩn khi cần thiết.
- Mọi phản hồi lỗi API phải có cấu trúc gồm cả `error_code` (Tiếng Anh in hoa) và `message` (Tiếng Việt dễ hiểu).

---

## 3. Ranh giới kiến trúc bất biến (Level 3 Platform)

1. **Control Plane (Modular Monolith):** FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic + PostgreSQL (RLS). Không tách mỗi module nội bộ thành một microservice; giữ ranh giới module sạch sẽ (`identity`, `tenants`, `workspaces`, `plugins`, `connectors`, `connections`, `pipelines`, `engines`, `runtimes`, `jobs`, `secrets`, `audit`).
2. **Data Plane (Độc lập):** PostgreSQL Transactional Outbox -> Outbox Relay -> Redis / Celery -> Worker Manager & Runtime Manager -> Isolated Docker Runtime. Control Plane không tự thực thi workload xử lý dữ liệu dài hạn hoặc chạy mã plugin.
3. **Cấu trúc `uv` Workspace Monorepo:** Tách biệt vật lý:
   - `packages/uip-core`: Chỉ phụ thuộc Python 3.11+ stdlib và `pydantic>=2.0`. **Cấm tuyệt đối** import FastAPI, Obsei, Docker SDK, SQLAlchemy, Celery, Redis hoặc thư viện kết nối mạng/DB.
   - `packages/uip-plugin-sdk`: Hợp đồng phát triển plugin/connector độc lập.
   - `packages/uip-engine-obsei`: Adapter tích hợp Obsei 1.x.
   - `packages/uip-sdk`: Python Client SDK độc lập cho ứng dụng ngoài.
   - `services/control-plane`, `services/data-plane`, `plugins/*`, `frontend/`.
4. **Domain tách bạch:** Phân biệt rõ `ConnectorDefinition` (metadata từ Plugin), `Connection` (endpoint + `SecretReference` dùng lại trong Workspace), và `ConnectorInstance` (cấu hình cụ thể của input/output trong Pipeline).
5. **Trung thực với thư viện thực tế:** Không bịa đặt API. Nếu dùng `obsei` (`>=1.1.0,<2.0.0`), phải cài thật qua `uv` ở Phase 0 để kiểm tra mã nguồn, CLI (`obsei init`, `run`, `serve`, `doctor`), cấu hình `obsei.yaml` và Encrypted DuckDB. Không sửa mã nguồn của Obsei.

---

## 4. Ràng buộc bảo mật & cô lập sống còn

1. **Không chạy plugin/connector trong Control Plane:** Ngay cả thao tác `verify_connection` hay `schema_discovery` cũng phải đẩy qua Data Plane dưới dạng *Ephemeral Diagnostic Task* có timeout ngắn.
2. **Cách ly Docker socket:** Tiến trình FastAPI công khai của Control Plane không được truy cập Docker daemon. Chỉ `RuntimeManager` đáng tin cậy mới được khởi chạy runtime theo allowlist image/digest.
3. **Cách ly DB của Control Plane:** Runtime container không bao giờ được giữ thông tin đăng nhập PostgreSQL của Control Plane.
4. **Obsei Encrypted DuckDB Single-Writer:** Mỗi runtime phải có thư mục dữ liệu, file DuckDB riêng, `OBSEI_DB_KEY` và pseudonym salt riêng qua `SecretProvider`; không chia sẻ file DuckDB writable giữa các container/process song song.
5. **Multi-tenancy:** Mọi bảng sở hữu bởi Tenant phải có `tenant_id`, áp dụng kiểm tra ở cả Service, Repository và PostgreSQL Row-Level Security (RLS) bằng user database non-superuser.

---

## 5. Quy trình làm việc theo Phase & Hard Phase Gates

- Thực hiện tuần tự từ **Phase 0 -> Phase 8**. Đọc prompt chi tiết tại `.agent/prompts/phase-0X-*.md`.
- Mỗi Phase phải đi đủ 11 bước quy định trong `.agent/rules/04-workflow-and-phase-gates.md`.
- Không bao giờ báo cáo hoàn thành hoặc test pass khi chưa chạy lệnh kiểm thử thực tế (`pytest`, `ruff`, `mypy`/`pyright`).
- **HARD STOP:** Kết thúc mỗi Phase, cập nhật tài liệu `docs/`, ghi báo cáo vào `docs/reports/phase-0X-report.md` (phân loại rõ: *Đã triển khai / Đã kiểm thử / Đang sử dụng mock / Chưa triển khai / Cần hạ tầng bên ngoài*), cập nhật `.agent/state/PHASE_TRACKER.md`, rồi **dừng lại để người dùng nghiệm thu** trước khi chuyển Phase tiếp theo.
