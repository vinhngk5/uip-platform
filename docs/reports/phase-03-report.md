# Báo Cáo Nghiệm Thu Phase 3 — Engine Abstraction & Obsei 1.x Adapter

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 3 — Engine Abstraction & Obsei 1.x Adapter (`packages/uip-engine-obsei`)
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 3

1. Gỡ nhóm thăm dò tạm `obsei-probe` khỏi `pyproject.toml` gốc và đưa phụ thuộc `obsei>=1.1.0,<2.0.0` chính thức vào gói `packages/uip-engine-obsei`, tuyệt đối không sửa `packages/uip-core` hay `plugins/uip-plugin-builtin-core`.
2. Triển khai `EngineRegistry`, `CompatibilityMatrix`, các thành phần chuyển đổi/định tuyến trung lập (`FieldMappingTransform`, `FilterTransform`, `MetadataEnrichmentTransform`, `ConditionalMultiSinkRouter`).
3. Triển khai `ObseiEngineAdapter` dựa trên API thực tế của `obsei==1.1.1` (`ObseiConfig`, `obsei.core.record.Record`, `obsei.core.protocols`, `obsei.pipeline.run`, `obsei.privacy.names.redactor_for`, `obsei.store.Store`), cô lập thư mục runtime và tệp DuckDB single-writer với `OBSEI_DB_KEY`, `OBSEI_PSEUDONYM_SALT`, `OBSEI_EGRESS_MODE`.
4. Triển khai `MockEngineAdapter` thay thế hoàn toàn `ObseiEngineAdapter` trên cùng `PipelineDefinition` và đầu nối `uip-plugin-builtin-core`.
5. Chạy đầy đủ unit tests, integration tests, architecture tests, `ruff`, và `mypy --strict`.

---

## 2. Bảng Kiểm Acceptance Criteria của Phase 3

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Cài đặt `packages/uip-engine-obsei` (`ObseiEngineAdapter`, ánh xạ `IntegrationRecord`, cấp phát DuckDB dir + `OBSEI_DB_KEY` riêng) và `MockEngineAdapter` | Đạt | `packages/uip-engine-obsei/src/uip_engine_obsei/{obsei_adapter,mock_adapter,mappers,bridge,transforms}.py` |
| Cài đặt Engine Registry, Capability Negotiation và Compatibility Matrix | Đạt | `packages/uip-engine-obsei/src/uip_engine_obsei/registry.py` & `test_mock_engine_and_registry.py` |
| Kiểm thử chứng minh Obsei chạy qua adapter độc lập và `MockEngineAdapter` thay thế được mà không sửa `uip-core` hay connectors | Đạt | `test_obsei_adapter_and_isolation.py`, `test_mock_engine_and_registry.py` & không có thay đổi nào ở `uip-core`/`uip-plugin-builtin-core` |
| Cập nhật `docs/design/engine-abstraction.md`, `docs/development/phat-trien-engine.md`, và `docs/reports/phase-03-report.md` | Đạt | Đã hoàn thiện cả 3 tài liệu Tiếng Việt + ghi `DEC-010` vào `DECISION_LOG.md` |

---

## 3. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình workspace: `pyproject.toml` (gỡ `obsei-probe`, thêm `packages/uip-engine-obsei`), `uv.lock`, `packages/uip-engine-obsei/pyproject.toml` (`hatchling`, chỉ phụ thuộc `uip-core` và `obsei>=1.1.0,<2.0.0`).
- `packages/uip-engine-obsei/src/uip_engine_obsei/`:
  - `registry.py`: `EngineRegistry`, `RegisteredEngine`, `CompatibilityMatrix`.
  - `transforms.py`: `FieldMappingTransform`, `FilterTransform`, `MetadataEnrichmentTransform`, `ConditionalMultiSinkRouter`, `RoutingConditionRule`.
  - `mappers.py`: `integration_record_to_obsei_record`, `obsei_record_to_integration_record`, `compile_obsei_config`.
  - `bridge.py`: `UipSourceToObseiBridge`, `UipSinkToObseiBridge`, `ObseiPluginBridge`.
  - `obsei_adapter.py`: `ObseiEngineAdapter` (cô lập `execution_dir` + `obsei.duckdb` riêng, bắt buộc `OBSEI_DB_KEY` khi `allow_unencrypted_store=False`, PII redaction thực tế qua `obsei.privacy.names.redactor_for`, `OBSEI_EGRESS_MODE`).
  - `mock_adapter.py`: `MockEngineAdapter`.
  - `__init__.py`, `py.typed`.
- Kiểm thử & Kiến trúc:
  - `packages/uip-engine-obsei/tests/{test_mappers_and_transforms,test_obsei_adapter_and_isolation,test_mock_engine_and_registry}.py`.
  - `tests/architecture/test_engine_boundaries.py`.
- Tài liệu & State: `docs/design/engine-abstraction.md`, `docs/development/phat-trien-engine.md`, `docs/reports/phase-03-report.md`, `.agent/state/DECISION_LOG.md` (`DEC-010`), `.agent/state/PHASE_TRACKER.md`.

### 2. `Đã kiểm thử`
- `uv sync --offline --group dev`: exit code `0` (cài `uip-engine-obsei==0.1.0` và `obsei==1.1.1`).
- `uv run pytest -v`: **`73 passed in 3.58s`** (62 tests Phase 1–2 + 11 tests Phase 3 gồm `ObseiConfig` validation, ánh xạ 2 chiều, chạy thực tế `CsvSourceConnector -> ObseiEngineAdapter (PII redaction + DuckDB cô lập 2 runtime) -> JsonlSinkConnector`, kiểm tra từ chối thiếu `OBSEI_DB_KEY` và nhánh `OBSEI_ENCRYPTION_UNAVAILABLE`, `MockEngineAdapter` thay thế `ObseiEngineAdapter`, và 3 AST architecture tests cho tầng Engine).
- `uv run ruff check .`: **`All checks passed!`** (exit code `0`).
- `uv run ruff format --check .`: **`50 files already formatted`** (exit code `0`).
- `uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core tests`: **`Success: no issues found in 47 source files`** (`strict = true`, `python_version = "3.11"`, exit code `0`).

### 3. `Đang sử dụng mock`
- `MockEngineAdapter` (`uip_engine_obsei.mock_adapter`) là engine giả lập trong bộ nhớ dùng để kiểm chứng tính trung lập của `EngineAdapter` và thử nghiệm pipeline không cần DuckDB/Obsei.
- `_DictSecretProvider` trong `test_obsei_adapter_and_isolation.py` giả lập hợp đồng `SecretProvider` trước khi triển khai provider chính thức ở Phase 6.

### 4. `Chưa triển khai`
- Phase 4: `services/control-plane` (FastAPI Modular Monolith, SQLAlchemy 2.x, Alembic, PostgreSQL RLS, OIDC + Local JWKS, RBAC).
- Phase 5–8: `services/data-plane`, Security & Observability, `frontend/`, `packages/uip-sdk`, Docker & CI.

### 5. `Cần hạ tầng bên ngoài`
- **DuckDB `httpfs` extension (mã hóa Encrypted DuckDB at rest):** Đã cài `httpfs` thành công ở môi trường host (`~/.duckdb/extensions`), tuy nhiên bên trong sandbox bị cô lập hệ thống tệp nên `httpfs_installed()` trả về `False`. Vì vậy trong sandbox, test đã kiểm chứng trung thực cả nhánh fail-closed `OBSEI_ENCRYPTION_UNAVAILABLE` (khi `allow_unencrypted_store=False`) lẫn luồng E2E `ObseiEngineAdapter` chạy 2 runtime cô lập với `allow_unencrypted_store=True`. Khi đóng gói `uip-obsei-runtime` ở Phase 8, cần cài sẵn `httpfs` vào `OBSEI_DUCKDB_EXTENSIONS` trong Docker image để bật mã hóa DuckDB mặc định ở môi trường air-gapped.

---

## 4. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run pytest -v
73 passed in 3.58s

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
50 files already formatted

$ uv run mypy packages/uip-core packages/uip-plugin-sdk packages/uip-engine-obsei plugins/uip-plugin-builtin-core tests
Success: no issues found in 47 source files
```

---

## 5. Giả định & Rủi ro Còn Tồn Đọng

1. **Cài sẵn `OBSEI_DUCKDB_EXTENSIONS` trong Runtime Docker Image:** Để `ObseiEngineAdapter` chạy ở chế độ mã hóa mặc định (`allow_unencrypted_store=False`) trong container `read_only` và `air_gapped`, `Dockerfile` của `uip-obsei-runtime` tại Phase 8 bắt buộc phải chạy bước tiền cài đặt `INSTALL httpfs` vào thư mục cố định và cấu hình `OBSEI_DUCKDB_EXTENSIONS`.
2. **Quản lý `ConnectorResolver` ở Data Plane:** Tại Phase 3, `ObseiEngineAdapter` và `MockEngineAdapter` nhận `connector_resolver` qua dependency injection nhằm giữ `uip-engine-obsei` không phụ thuộc cứng vào `uip-plugin-sdk`. Tại Phase 5 (`services/data-plane`), `Worker` sẽ kết nối `PluginRegistry` vào `connector_resolver` này.
