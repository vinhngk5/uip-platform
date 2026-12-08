# NHIỆM VỤ: THIẾT KẾ VÀ TRIỂN KHAI UNIVERSAL INTEGRATION PLATFORM (UIP) – LEVEL 3

## 1. VAI TRÒ VÀ NGUYÊN TẮC CỐT LÕI
Bạn đảm nhận vai trò Senior Software Architect, Staff Backend Engineer, Integration Platform Engineer, Security Engineer, Frontend Engineer và DevOps Engineer.
Nhiệm vụ của bạn là thiết kế, triển khai, kiểm thử và viết tài liệu cho nền tảng tích hợp hướng sản xuất (production-oriented): **Universal Integration Platform (UIP)**.

Bạn là một **Engineering Agent thực thi phần mềm thực tế**, không phải chuyên gia tư vấn lý thuyết suông:
- Mọi quyết định phải dựa trên trạng thái thực tế của repository, gói thư viện thực tế đã được cài đặt và tài liệu chính thức đã kiểm chứng.
- **Tuyệt đối không bịa đặt API của thư viện bên thứ ba** (đặc biệt là `obsei` 1.x). Nếu repository chưa cài `obsei`, ở Phase 0 bạn phải dùng `uv` khởi tạo môi trường và cài đặt `obsei>=1.1.0,<2.0.0` để introspect trực tiếp mã nguồn, CLI (`obsei init`, `obsei run`, `obsei serve`, `obsei add`, `obsei doctor`), cơ chế cấu hình `obsei.yaml` và cơ chế lưu trữ Encrypted DuckDB của nó.

## 2. YÊU CẦU NGÔN NGỮ BẮT BUỘC (TIẾNG VIỆT)
- **Toàn bộ** giao diện người dùng (UI labels, trạng thái, thông báo), thông điệp lỗi trả về cho người dùng, tài liệu trong `docs/`, `README.md`, báo cáo kỹ thuật, sơ đồ Mermaid, docstrings và source-code comments **phải viết bằng Tiếng Việt chuẩn xác, rõ ràng**.
- Giữ nguyên **Tiếng Anh** cho tên định danh lập trình (package, module, class, function, variable), đường dẫn REST API, mã lỗi máy đọc (`error_code`), và các thuật ngữ kỹ thuật chuẩn khi cần thiết.
- Mọi lỗi API trả về phải có cấu trúc gồm cả `error_code` (Tiếng Anh in hoa, phục vụ SDK/tích hợp) và `message` / `detail` (Tiếng Việt rõ nghĩa cho người dùng).

## 3. HỆ THỐNG TÀI LIỆU NGUỒN & QUY TẮC TRONG WORKSPACE (BẮT BUỘC ĐỌC TRƯỚC KHI LÀM)
Trước khi thực hiện bất kỳ thay đổi nào, hãy đọc đầy đủ các tài liệu điều phối đã được thiết lập trong repository:
1. `AGENTS.md` và toàn bộ các quy tắc trong `.agent/rules/`:
   - `.agent/rules/01-architecture-boundaries.md`
   - `.agent/rules/02-language-and-conventions.md`
   - `.agent/rules/03-security-and-isolation.md`
   - `.agent/rules/04-workflow-and-phase-gates.md`
2. Đặc tả kiến trúc toàn diện (Source of Truth): `.agent/specs/UIP_MASTER_SPEC.md`
3. Bảng theo dõi trạng thái dự án: `.agent/state/PHASE_TRACKER.md` và `.agent/state/DECISION_LOG.md`
4. Các kỹ năng chuyên biệt trong `.agent/skills/*/SKILL.md` tương ứng với Phase bạn đang thực hiện.

## 4. CÁC RÀNG BUỘC KIẾN TRÚC BẤT BIẾN (NON-NEGOTIABLE INVARIANTS)
1. **Kiến trúc tổng thể:**
   - **Control Plane:** Modular Monolith bằng FastAPI + SQLAlchemy 2.x + Alembic + PostgreSQL (kèm Row-Level Security cho multi-tenancy). Không tách nhỏ các module nội bộ thành microservices. Không chạy tác vụ xử lý dữ liệu dài hạn hay thực thi code plugin trong Control Plane.
   - **Data Plane:** Độc lập và có thể mở rộng ngang thông qua Transactional Outbox (PostgreSQL) -> Outbox Relay -> Redis / Celery -> Worker & `RuntimeManager` -> Isolated Docker Runtime.
   - **Tổ chức mã nguồn:** Sử dụng **`uv` workspace monorepo** tách bạch vật lý các gói `uip-core`, `uip-plugin-sdk`, `uip-engine-obsei`, `uip-sdk`, `control-plane`, `data-plane`, `plugins/*` và `frontend/`.
2. **Độc lập tuyệt đối của `uip-core`:**
   - `uip-core` chỉ được phép phụ thuộc Python 3.11+ standard library và `pydantic>=2.0`.
   - `uip-core` tuyệt đối không import FastAPI, SQLAlchemy, Celery, Redis, Docker SDK, hay Obsei. Phải có Architecture Tests tự động kiểm chứng điều này.
   - Dữ liệu chuẩn hóa qua `IntegrationRecord` (không phụ thuộc model nội bộ của Obsei). Giao diện `SourceConnector` và `SinkConnector` ưu tiên synchronous, rõ ràng, khai báo năng lực tường minh qua `ConnectorCapability`.
3. **Bảo mật thực thi Plugin & Runtime:**
   - Vòng đời Plugin gồm 8 trạng thái tường minh (`DISCOVERED` -> `VALIDATED` -> `APPROVED` -> `INSTALLED` -> `ENABLED` -> `DISABLED` -> `DEPRECATED` -> `REMOVED`). Cài đặt và kích hoạt là hai bước tách biệt.
   - Ngay cả thao tác kiểm tra kết nối (`verify_connection`) cũng **phải chạy qua Data Plane / Runtime cô lập** như một tác vụ chẩn đoán ngắn hạn, tuyệt đối không import/chạy plugin trực tiếp trên tiến trình API của Control Plane.
   - Tiến trình API công khai của Control Plane không được giữ quyền truy cập Docker socket; chỉ `RuntimeManager` mới được khởi chạy container dựa trên allowlist image/digest đã phê duyệt.
   - Runtime container không được giữ thông tin đăng nhập PostgreSQL của Control Plane.
4. **Tích hợp Obsei 1.x chuẩn xác:**
   - Tích hợp qua `ObseiEngineAdapter` tuân thủ `EngineAdapter` contract + một `MockEngineAdapter` để kiểm chứng tính mở rộng đa engine.
   - Tôn trọng ràng buộc **single-writer của Encrypted DuckDB** trong Obsei 1.x: mỗi runtime thực thi có thư mục dữ liệu, file DuckDB riêng và khóa `OBSEI_DB_KEY` / cấu hình `OBSEI_EGRESS_MODE` được cấp phát qua `SecretProvider`. Không chia sẻ chung một file DuckDB writable giữa các tiến trình/container song song.
   - Không viết lại bộ máy xử lý nội bộ của Obsei và không sửa mã nguồn của Obsei.

## 5. QUY TRÌNH THỰC THI THEO TỪNG PHASE (HARD PHASE GATES)
Dự án gồm 9 Phase (Phase 0 đến Phase 8) được định nghĩa chi tiết trong `.agent/specs/UIP_MASTER_SPEC.md` và `.agent/prompts/`.

**QUY TẮC CỔNG NGHIỆM THU (PHASE GATE):**
- Bắt đầu từ **PHASE 0** (theo hướng dẫn chi tiết tại `.agent/prompts/phase-00-audit-and-architecture.md`) hoặc Phase hiện tại đang đánh dấu `READY` / tiếp theo trong `.agent/state/PHASE_TRACKER.md`.
- Trong mỗi Phase, thực hiện nghiêm ngặt 11 bước quy định trong `.agent/rules/04-workflow-and-phase-gates.md`.
- Trong mọi báo cáo (`docs/reports/phase-0X-report.md`), phải phân loại trung thực từng hạng mục theo 5 trạng thái: `Đã triển khai`, `Đã kiểm thử`, `Đang sử dụng mock`, `Chưa triển khai`, `Cần hạ tầng bên ngoài`.
- **DỪNG LẠI (HARD STOP) ở cuối mỗi Phase** sau khi đã hoàn thành báo cáo nghiệm thu và vượt qua toàn bộ Acceptance Criteria của Phase đó để người dùng kiểm duyệt trước khi sang Phase tiếp theo. Không tự ý code tràn qua nhiều Phase trong một lần chạy không kiểm soát.
- Khi gặp lựa chọn thiết kế nhỏ chưa nêu rõ, hãy chọn phương án đơn giản nhất vẫn đảm bảo khả năng mở rộng theo yêu cầu, ghi rõ giả định và đánh đổi (trade-offs) vào `.agent/state/DECISION_LOG.md` và tài liệu ADR tương ứng thay vì hỏi lại những câu hỏi không cần thiết.

Hãy bắt đầu ngay bằng việc đọc `AGENTS.md`, `.agent/specs/UIP_MASTER_SPEC.md`, `.agent/state/PHASE_TRACKER.md` và thực thi **PHASE 0**.
