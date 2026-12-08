---
name: obsei-engine-integration
description: >-
  Hướng dẫn kiểm tra gói obsei>=1.1.0 thực tế, thiết kế ObseiEngineAdapter, ánh xạ IntegrationRecord,
  cấu hình OBSEI_DB_KEY/OBSEI_EGRESS_MODE và cô lập Encrypted DuckDB single-writer. Kích hoạt ở Phase 0, Phase 3 và Phase 5.
---

# Kỹ Năng: Tích Hợp Execution Engine Obsei 1.x

## Nguyên tắc vàng: Không suy diễn API Obsei
Obsei `1.x` (`>=1.0`, hiện tại `1.1.x`) là bản viết lại hoàn toàn so với Obsei `0.0.x` (đã lỗi thời). Tuyệt đối không dùng các class cũ của `0.0.x` (như `BaseSource`, `BaseAnalyzer` cũ nếu không còn tồn tại trong `1.x`) khi chưa kiểm chứng trực tiếp.

## Quy trình kiểm chứng gói Obsei thực tế (Phase 0 & Phase 3)

1. Cài đặt `obsei>=1.1.0,<2.0.0` trong môi trường `uv` (hoặc `uip-engine-obsei` / runtime environment):
   - Chạy `uv run python -c "import obsei, inspect; print(obsei.__version__, obsei.__file__)"`
   - Chạy `uv run obsei --help` để xem toàn bộ subcommands (`init`, `try`, `run`, `add`, `serve`, `doctor`, `eval`, ...).
   - Inspect trực tiếp thư mục cài đặt của `obsei` để xác nhận chính xác:
     - Định dạng schema của `obsei.yaml` (sources, sinks, PII redaction, LLM/classifier config, routing rules).
     - Cơ chế tạo và sử dụng `.obsei/secrets.env`, biến môi trường `OBSEI_DB_KEY`, `OBSEI_EGRESS_MODE`, pseudonym salt.
     - Các built-in sources, sinks và cơ chế mở rộng / webhook / MCP / Python API nội bộ.

2. Ghi chép kết quả introspect:
   - Lưu bằng chứng phiên bản, danh sách modules, CLI contract và schema `obsei.yaml` đã kiểm chứng vào `docs/design/engine-abstraction.md` và `docs/decisions/ADR-003-engine-abstraction.md`.

## Quy chuẩn thiết kế `ObseiEngineAdapter`

1. **Tách bạch hoàn toàn với `uip-core`:**
   - `uip-engine-obsei` implement interface `EngineAdapter` định nghĩa trong `uip-core`.
   - Ánh xạ tường minh giữa `IntegrationRecord` (UIP) và cấu trúc payload/CloudEvents/JSONL của Obsei 1.x mà không để kiểu dữ liệu Obsei rò rỉ vào `uip-core`.

2. **Quản lý Encrypted DuckDB Single-Writer:**
   - Mỗi lần thực thi runtime độc lập phải được cấp phát:
     - `runtime_data_dir` riêng (ví dụ: `/var/lib/uip/runtimes/<runtime_id>/`).
     - File DuckDB riêng trong thư mục đó.
     - `OBSEI_DB_KEY` và pseudonym salt riêng lấy từ `SecretProvider`.
   - Tuyệt đối không cho 2 tiến trình/container Obsei cùng mount ghi vào 1 file `.duckdb`.

3. **Chứng minh tính trung lập Engine:**
   - Luôn triển khai song song `MockEngineAdapter` (đáp ứng cùng `EngineAdapter` contract) để test pipeline, capability negotiation và xác minh có thể thêm engine mới mà không chạm vào `uip-core` hay các connector hiện có.
