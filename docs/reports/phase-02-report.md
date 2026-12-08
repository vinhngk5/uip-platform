# Báo Cáo Nghiệm Thu Phase 2 — Hệ Thống Plugin & Connector

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 2 — Hệ thống Plugin (`uip-plugin-sdk`) & Bộ 7 Connectors Khởi đầu (`uip-plugin-builtin-core`)
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 2

1. Mở rộng `uv` workspace với 2 thành viên mới: `packages/uip-plugin-sdk` và `plugins/uip-plugin-builtin-core`, giữ nguyên vẹn `packages/uip-core`.
2. Triển khai `uip-plugin-sdk` gồm: lớp cơ sở `BaseSourceConnector` / `BaseSinkConnector`, `PluginPackage`, cơ chế bảo vệ chống Path Traversal và SSRF, `PluginDiscovery` qua Python entry points (`uip.plugins`), `PluginRegistry` quản lý vòng đời 8 trạng thái + SHA-256 + `ConnectorDefinition`/`Connection`/`ConnectorInstance`, và bộ kiểm thử hợp đồng dùng chung `ConnectorContractTestSuite` (`SourceContractTestSuite` / `SinkContractTestSuite`).
3. Triển khai `plugins/uip-plugin-builtin-core` đóng gói chuẩn Python wheel (`.whl`) với 7 connectors: `csv-source`, `json-source`, `rest-api-source`, `sql-source`, `jsonl-sink`, `webhook-sink`, `sql-sink`.
4. Kiểm chứng 100% qua `ConnectorContractTestSuite`, kiểm thử đăng ký plugin ngoài không sửa `uip-core`, Architecture Tests AST, build `.whl`, `pytest`, `ruff` và `mypy --strict`.

---

## 2. Bảng Kiểm Acceptance Criteria của Phase 2

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Cài đặt `packages/uip-plugin-sdk` và cơ chế discovery (Python entry points), validation, versioning, `ConnectorDefinition` / `Connection` / `ConnectorInstance` | Đạt | `packages/uip-plugin-sdk/src/uip_plugin_sdk/{base,registry,security,testing}.py` và `test_registry_and_lifecycle.py` |
| Cài đặt `ConnectorContractTestSuite` và bộ connector khởi đầu (CSV, JSON/JSONL, REST API, SQL; Output: JSONL, Webhook, SQL) | Đạt | 7 connectors trong `plugins/uip-plugin-builtin-core/src/uip_plugin_builtin_core/connectors/` vượt qua `test_connector_contracts.py` |
| Chứng minh phát triển và đăng ký connector mới không cần sửa `uip-core` | Đạt | `test_entry_point_discovery_lifecycle_and_unapproved_blocking` đăng ký `acme.custom.connector` mới + build wheel `uip_plugin_builtin_core-0.1.0-py3-none-any.whl` thành công |
| Cập nhật `docs/design/plugin-system.md`, `docs/design/connector-system.md`, `docs/development/phat-trien-*.md`, và `docs/reports/phase-02-report.md` | Đạt | Đã cập nhật toàn bộ 5 tài liệu bằng Tiếng Việt |

---

## 3. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình workspace: `pyproject.toml`, `uv.lock`, `packages/uip-plugin-sdk/pyproject.toml`, `plugins/uip-plugin-builtin-core/pyproject.toml` (khai báo `[project.entry-points."uip.plugins"]`).
- `packages/uip-plugin-sdk/src/uip_plugin_sdk/`:
  - `security.py`: `validate_safe_path`, `validate_safe_url` (chống Path Traversal và SSRF).
  - `base.py`: `validate_pydantic_config`, `parse_config_or_raise`, `BaseSourceConnector`, `BaseSinkConnector`, `PluginPackage`.
  - `registry.py`: `compute_file_sha256`, `verify_artifact_sha256`, `PluginDiscovery`, `PluginRegistry` (vòng đời 8 bước, tách biệt `INSTALLED` & `ENABLED`, chặn thực thi plugin chưa `ENABLED`).
  - `testing.py`: `SourceContractTestSuite`, `SinkContractTestSuite`, `ConnectorContractTestSuite`.
- `plugins/uip-plugin-builtin-core/src/uip_plugin_builtin_core/`:
  - `schemas.py` & `plugin.py` (`PLUGIN_MANIFEST`, `register_plugin`).
  - 4 Input connectors: `csv_source.py`, `json_source.py`, `rest_api_source.py`, `sql_source.py`.
  - 3 Output connectors: `jsonl_sink.py`, `webhook_sink.py`, `sql_sink.py`.
- Kiểm thử & Kiến trúc:
  - `packages/uip-plugin-sdk/tests/{test_security_guards,test_registry_and_lifecycle}.py`.
  - `plugins/uip-plugin-builtin-core/tests/{test_builtin_plugin_manifest,test_connector_contracts}.py`.
  - `tests/architecture/test_plugin_boundaries.py`.
- Tài liệu: `docs/design/plugin-system.md`, `docs/design/connector-system.md`, `docs/development/phat-trien-plugin.md`, `docs/development/phat-trien-connector.md`, `plugins/uip-plugin-builtin-core/README.md`, `docs/reports/phase-02-report.md`.

### 2. `Đã kiểm thử`
- `uv sync --offline --group dev`: exit code `0`, cài đặt editable `uip-plugin-sdk==0.1.0` và `uip-plugin-builtin-core==0.1.0`.
- `uv build --offline --package uip-plugin-builtin-core --out-dir dist`: tạo thành công `uip_plugin_builtin_core-0.1.0-py3-none-any.whl` chứa `entry_points.txt` nhóm `[uip.plugins]` (đã dọn thư mục tạm `dist/` sau khi kiểm chứng).
- `uv run pytest -v`: **`62 passed in 1.55s`** (17 tests Phase 1 + 45 tests Phase 2, gồm cả `ConnectorContractTestSuite` cho 7 connectors, test SSRF/Path Traversal, test vòng đời 8 bước, test plugin tùy chỉnh mới và AST architecture tests).
- `uv run ruff check .`: **`All checks passed!`** (exit code `0`).
- `uv run ruff format --check .`: **`39 files already formatted`** (exit code `0`).
- `uv run mypy packages/uip-core packages/uip-plugin-sdk plugins/uip-plugin-builtin-core tests`: **`Success: no issues found in 36 source files`** (`strict = true`, `python_version = "3.11"`, exit code `0`).

### 3. `Đang sử dụng mock`
- `RestApiSourceConnector` và `WebhookSinkConnector` trong `plugins/uip-plugin-builtin-core/tests/test_connector_contracts.py` sử dụng **`httpx.MockTransport`** để kiểm thử HTTP GET/POST, phân trang, bearer/api_key auth và header `Idempotency-Key` một cách xác định không cần mạng.
- `test_entry_point_discovery_lifecycle_and_unapproved_blocking` sử dụng entry point giả lập in-memory cho plugin mẫu `acme.custom.connector` (trong khi `test_builtin_plugin_discovered_via_real_entry_points` dùng `importlib.metadata.entry_points` thật).

### 4. `Chưa triển khai`
- Phase 3: `packages/uip-engine-obsei` (`ObseiEngineAdapter`, `MockEngineAdapter`, Capability Negotiation nâng cao).
- Phase 4: `services/control-plane` (FastAPI, SQLAlchemy 2.x, PostgreSQL RLS, OIDC + Local JWKS).
- Phase 5–8: `services/data-plane`, Security & Observability, `frontend/`, `packages/uip-sdk`, Docker & CI.

### 5. `Cần hạ tầng bên ngoài`
- Để kiểm thử connector REST API/Webhook với dịch vụ thật ngoài Internet hoặc SQL connector với PostgreSQL server thật (thay cho SQLite cục bộ ở Phase 2), cần hạ tầng mạng và dịch vụ ngoài tương ứng ở Phase 4/5/8.

---

## 4. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run pytest -v
62 passed in 1.55s

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
39 files already formatted

$ uv run mypy packages/uip-core packages/uip-plugin-sdk plugins/uip-plugin-builtin-core tests
Success: no issues found in 36 source files
```

---

## 5. Giả định & Rủi ro Còn Tồn Đọng

1. **SQL Connector Backend:** Ở Phase 2, `sql-source` và `sql-sink` sử dụng `sqlite3` chuẩn Python để kiểm thử xác định hoàn toàn offline; khi mở rộng sang PostgreSQL/MySQL qua `Connection` ở các Phase sau có thể bổ sung driver SQLAlchemy/psycopg theo đúng `ConnectorContractTestSuite` mà không thay đổi giao diện `SourceConnector`/`SinkConnector`.
2. **SSRF DNS Resolution:** `validate_safe_url` kiểm tra giao thức, tên miền nội bộ (`localhost`, `*.local`, `*.internal`, tên đơn nhãn) và địa chỉ IP literal mà chưa thực hiện tra cứu DNS động (để tránh phụ thuộc mạng trong kiểm thử đơn vị). Tại Phase 6 (Bảo mật nâng cao) cần bổ sung lớp kiểm tra IP sau phân giải DNS ở runtime egress để chống DNS rebinding.
