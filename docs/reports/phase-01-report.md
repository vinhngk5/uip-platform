# Báo Cáo Nghiệm Thu Phase 1 — Core (`uip-core`)

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 1 — Core (`packages/uip-core`) Domain & Contracts
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 1

1. Đăng ký `packages/uip-core` vào `uv` workspace monorepo với phụ thuộc duy nhất `pydantic>=2.0` (cùng Python 3.11+ stdlib).
2. Triển khai trọn vẹn 19 thực thể miền, `IntegrationRecord`, `PluginManifest` (14 trường), 6 hợp đồng `Protocol` (`SourceConnector`, `SinkConnector`, `EngineAdapter`, `SecretProvider`, `TransformationStep`, `Router`), `ConnectorCapability` + Capability Negotiation, 3 máy trạng thái tường minh (`PluginState` 8 bước, `PipelineState` 6 bước, `JobState` 7 bước) và hệ thống ngoại lệ song ngữ (`error_code` Tiếng Anh IN HOA + `message` Tiếng Việt).
3. Viết Unit Tests và Architecture Tests (phân tích AST) chứng minh `uip-core` hoàn toàn độc lập.
4. Vượt qua toàn bộ kiểm tra `pytest`, `ruff check`, `ruff format --check` và `mypy --strict`, cập nhật tài liệu `docs/design/` và gửi nghiệm thu.

---

## 2. Bảng Kiểm Acceptance Criteria của Phase 1

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Cài đặt `packages/uip-core` với đầy đủ Domain entities, `SourceConnector`, `SinkConnector`, `IntegrationRecord`, `ConnectorCapability`, `PluginManifest`, `EngineAdapter`, state machines và exceptions chuẩn | Đạt | `packages/uip-core/src/uip_core/{entities,records,contracts,enums,manifest,state_machines,capabilities,exceptions}.py` |
| Unit tests cho toàn bộ Core contracts và state transitions đạt 100% pass | Đạt | `uv run pytest -v` -> `17 passed in 1.79s` (15 unit tests + 2 architecture tests) |
| Architecture test chứng minh `uip-core` chỉ dùng Python stdlib + `pydantic>=2.0`, hoàn toàn không import FastAPI/Obsei/Docker/SQLAlchemy/Redis/Celery | Đạt | `tests/architecture/test_uip_core_boundaries.py` (2/2 test pass) |
| Cập nhật `docs/design/domain-model.md`, `docs/design/core-contracts.md`, và `docs/reports/phase-01-report.md` | Đạt | Đã cập nhật cả 3 tài liệu bằng Tiếng Việt |

---

## 3. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình workspace & đóng gói:
  - `pyproject.toml` (thêm `"packages/uip-core"` vào `[tool.uv.workspace].members`, `[tool.uv.sources]`, `mypy_path`).
  - `packages/uip-core/pyproject.toml` (`hatchling`, chỉ phụ thuộc `pydantic>=2.0.0`, `requires-python = ">=3.11"`).
  - `packages/uip-core/src/uip_core/py.typed`.
- Mã nguồn `packages/uip-core/src/uip_core/`:
  - `exceptions.py`: `UIPCoreError` và 14 lớp ngoại lệ chuyên biệt có `error_code`, `message` Tiếng Việt và `.to_dict()`.
  - `enums.py`: `ConnectorCapability` (10 năng lực), `ConnectorDirection`, `EngineCapability`, `PluginState` (8 trạng thái), `PipelineState` (6 trạng thái), `JobState` (7 trạng thái), `AttemptState`, `AuditResult`, `SystemRole`.
  - `state_machines.py`: `PLUGIN_TRANSITIONS`, `PIPELINE_TRANSITIONS`, `JOB_TRANSITIONS`, `can_transition_*`, `validate_*_transition`, `is_plugin_executable`.
  - `records.py`: `ArtifactReference` và `IntegrationRecord` (timezone-aware, `JsonValue`, `schema_version`, `trace_id`, `artifact_ref`).
  - `manifest.py`: `ConnectorDefinitionSpec`, `PluginDocumentation`, `CompatibilitySpec`, `PluginManifest` (14 trường, `extra="forbid"`), `validate_manifest_compatibility`.
  - `entities.py`: 19 thực thể miền cốt lõi (`Tenant`, `Workspace`, `Permission`, `Role`, `User`, `Plugin`, `PluginVersion`, `ConnectorDefinition`, `SecretReference`, `Connection`, `ConnectorInstance`, `PipelineDefinition`, `ExecutionEngine`, `Runtime`, `Worker`, `ExecutionJob`, `ExecutionAttempt`, `IntegrationRecord`, `AuditEvent`).
  - `contracts.py`: 6 `@runtime_checkable Protocol` (`SourceConnector`, `SinkConnector`, `EngineAdapter`, `SecretProvider`, `TransformationStep`, `Router`) và các DTO kết quả.
  - `capabilities.py`: `CompatibilityCheckResult`, `negotiate_engine_compatibility`, `require_engine_compatibility`.
  - `__init__.py`: Export toàn bộ public API.
- Kiểm thử:
  - `packages/uip-core/tests/{test_entities_and_records,test_manifest,test_state_machines,test_contracts_and_capabilities}.py`.
  - `tests/architecture/test_uip_core_boundaries.py`.
- Tài liệu Tiếng Việt: `docs/design/domain-model.md`, `docs/design/core-contracts.md`, `docs/reports/phase-01-report.md`, `.agent/state/PHASE_TRACKER.md`.

### 2. `Đã kiểm thử`
- Đồng bộ môi trường offline: `uv sync --offline --group dev` (exit code `0`, cài editable `uip-core==0.1.0`).
- Chạy kiểm thử toàn bộ: `uv run pytest -v` -> **`17 passed in 1.79s`** (0 failed, 0 skipped).
- Chạy linter & formatter:
  - `uv run ruff check .` -> **`All checks passed!`** (exit code `0`).
  - `uv run ruff format --check .` -> **`16 files already formatted`** (exit code `0`).
- Chạy kiểm tra kiểu tĩnh nghiêm ngặt (`strict = true`, `python_version = "3.11"`):
  - `uv run mypy packages/uip-core tests/architecture` -> **`Success: no issues found in 14 source files`** (exit code `0`).

### 3. `Đang sử dụng mock`
- Các bài unit test hợp đồng trong `packages/uip-core/tests/test_contracts_and_capabilities.py` sử dụng các lớp giả lập nội bộ tối thiểu (`_DummySource`, `_DummySink`, `_DummyEngine`, `_DummySecretProvider`, `_DummyTransform`, `_DummyRouter`) để kiểm chứng tính tương thích `Protocol` và capability negotiation trong phạm vi thuần `uip-core`.

### 4. `Chưa triển khai`
- Phase 2: `packages/uip-plugin-sdk`, `plugins/uip-plugin-builtin-core`, `ConnectorContractTestSuite`.
- Phase 3: `packages/uip-engine-obsei` (`ObseiEngineAdapter`, `MockEngineAdapter`).
- Phase 4: `services/control-plane` (FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL RLS, OIDC + Local JWKS).
- Phase 5–8: `services/data-plane`, Security & Observability, `frontend/`, `packages/uip-sdk`, Docker & CI.

### 5. `Cần hạ tầng bên ngoài`
- Không phát sinh yêu cầu hạ tầng bên ngoài mới cho riêng `uip-core` ở Phase 1 (toàn bộ quá trình cài đặt offline, pytest, ruff, mypy đều chạy thành công trong sandbox). Các hạ tầng PostgreSQL, Redis, MinIO, Docker Daemon vẫn sẽ cần từ Phase 4/5/8 như đã ghi nhận từ Phase 0.

---

## 4. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run pytest -v
============================= test session starts ==============================
platform linux -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0
rootdir: /home/vinhnguyen/Workspace/Project/pm01
configfile: pyproject.toml
testpaths: tests, packages, services, plugins
collecting ... 5 items -> collected 17 items
17 passed in 1.79s

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
16 files already formatted

$ uv run mypy packages/uip-core tests/architecture
Success: no issues found in 14 source files
```

---

## 5. Giả định & Rủi ro Còn Tồn Đọng

1. **Khóa `uv.lock` theo chế độ `--group dev`:** Lệnh `uv sync --offline --group dev` đã đồng bộ lại `.venv` để chỉ chứa `uip-core`, `pydantic` và bộ công cụ `dev` (`pytest`, `ruff`, `mypy`), gỡ bỏ tạm các gói thăm dò của `obsei-probe` ra khỏi `.venv` (đây là điều tích cực giúp môi trường test `uip-core` sạch sẽ). Khi chuyển sang Phase 3 (`uip-engine-obsei`), gói `obsei` sẽ được khai báo chính thức vào `packages/uip-engine-obsei/pyproject.toml`.
2. **Định dạng `role` / `permission`:** `Permission.code` hiện dùng regex `^[a-z]+:[a-z_]+$` (khớp với ví dụ `plugin:approve`, `pipeline:deploy`, `audit:read`). Nếu Phase 4 cần ký tự số hoặc gạch ngang trong mã quyền có thể mở rộng regex tương ứng mà không phá vỡ tương thích ngược.
