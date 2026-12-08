# Hợp Đồng Lõi (`uip-core` Contracts)

> **Trạng thái:** Đã triển khai và kiểm chứng đầy đủ tại **Phase 1** (`packages/uip-core`).

## 1. Nguyên tắc Độc lập & Ranh giới Phụ thuộc

Gói `packages/uip-core` là trung tâm của nguyên tắc *Đảo ngược Phụ thuộc (Dependency Inversion)*:
- **Phụ thuộc duy nhất:** Python 3.11+ Standard Library và `pydantic>=2.0`.
- **Tuyệt đối không** import FastAPI, Starlette, SQLAlchemy, Alembic, Celery, Redis, Docker SDK, Obsei, DuckDB, `httpx`, `requests` hay mã nguồn của `control-plane` / `data-plane`.
- Mọi hợp đồng đều dùng `typing.Protocol` có gắn `@runtime_checkable` trong `uip_core.contracts`.

---

## 2. Hợp đồng Đầu vào (`SourceConnector`) & Đầu ra (`SinkConnector`)

Cả hai hợp đồng sử dụng **chữ ký đồng bộ (synchronous)** để đơn giản hóa việc viết và kiểm thử plugin độc lập, tránh lan truyền `async` không cần thiết vào tầng connector:

### 2.1. `SourceConnector`

| Phương thức | Tham số chính | Giá trị trả về | Trách nhiệm |
|---|---|---|---|
| `validate_config` | `config` (`BaseModel \| dict`) | `ValidationResult` | Kiểm tra hợp lệ cấu hình đầu vào |
| `verify_connection` | `config`, `secrets` (tùy chọn) | `ConnectionCheckResult` | Kiểm tra kết nối tới nguồn (chỉ chạy trong Data Plane cô lập) |
| `read` | `config`, `cursor`, `limit`, `secrets` | `ReadBatchResult` | Đọc một lô `IntegrationRecord` kèm `next_cursor` phục hồi được |
| `capabilities` | *(không)* | `set[ConnectorCapability]` | Khai báo các năng lực thực sự triển khai |

### 2.2. `SinkConnector`

| Phương thức | Tham số chính | Giá trị trả về | Trách nhiệm |
|---|---|---|---|
| `validate_config` | `config` (`BaseModel \| dict`) | `ValidationResult` | Kiểm tra hợp lệ cấu hình đầu ra |
| `verify_connection` | `config`, `secrets` (tùy chọn) | `ConnectionCheckResult` | Kiểm tra khả năng kết nối và quyền ghi tới đích |
| `write` | `config`, `records`, `idempotency_key`, `secrets` | `DeliveryResult` | Ghi danh sách `IntegrationRecord` hỗ trợ lũy đẳng |
| `capabilities` | *(không)* | `set[ConnectorCapability]` | Khai báo các năng lực thực sự triển khai |

---

## 3. Các Hợp đồng Bổ trợ (`EngineAdapter`, `SecretProvider`, `TransformationStep`, `Router`)

- **`EngineAdapter`** (`uip_core.contracts`): Chuẩn hóa giao tiếp giữa nền tảng và từng bộ máy thực thi (`obsei`, `mock`, engine tương lai) gồm: `engine_type`, `capabilities()`, `validate_definition()`, `deploy()`, `submit_execution()`, `get_execution_status()`, `cancel_execution()`, `health_check()`.
- **`SecretProvider`** (`uip_core.contracts`): Trừu tượng hóa nguồn giải mã thông tin nhạy cảm (`provider_name`, `resolve(secret_key, tenant_id, version)`, `exists(secret_key, tenant_id)`).
- **`TransformationStep`** (`uip_core.contracts`): Bước xử lý/làm giàu dữ liệu trung lập (`name`, `transform(records) -> list[IntegrationRecord]`).
- **`Router`** (`uip_core.contracts`): Định tuyến bản ghi tới một hoặc nhiều đầu ra (`route(record, available_sink_ids) -> list[str]`).

---

## 4. Hệ thống Năng lực (`ConnectorCapability`) & Thương lượng Tương thích

### 10 Giá trị `ConnectorCapability` (`uip_core.enums`)
`PAGINATION`, `INCREMENTAL_SYNC`, `STREAMING`, `BATCH_READ`, `BATCH_WRITE`, `WEBHOOK_INGESTION`, `CONNECTION_TEST`, `SCHEMA_DISCOVERY`, `IDEMPOTENT_DELIVERY`, `RATE_LIMIT_AWARENESS`.

### Cơ chế Thương lượng Năng lực (`uip_core.capabilities`)
Hàm `negotiate_engine_compatibility()` và `require_engine_compatibility()` đối chiếu:
1. Trạng thái hoạt động của `ExecutionEngine` (`is_active`).
2. Các `EngineCapability` bắt buộc trong `PipelineDefinition.engine_requirements`.
3. Danh sách `supported_engines` và các `ConnectorCapability` yêu cầu của từng `ConnectorDefinition`.
Nếu không khớp, `require_engine_compatibility()` ném `EngineCapabilityMismatchError` (`error_code = "ENGINE_CAPABILITY_MISMATCH"`) kèm thông báo Tiếng Việt.

---

## 5. Mô hình Dữ liệu Chuẩn hóa (`IntegrationRecord`)

Định nghĩa tại `uip_core.records`:
- Bắt buộc thời gian có múi giờ (`event_time`, `ingested_at`).
- Hỗ trợ payload tương thích JSON (`dict[str, JsonValue]`), truy vết `trace_id`, tiến hóa lược đồ (`schema_version = "1.0"`), và `artifact_ref: ArtifactReference | None` (`uri`, `storage_backend`, `content_type`, `size_bytes`, `sha256` 64 hex) để không nhồi dữ liệu nhị phân kích thước lớn vào bản ghi.

---

## 6. Hệ thống Ngoại lệ Chuẩn hóa (`uip_core.exceptions`)

Mọi ngoại lệ kế thừa từ `UIPCoreError` và cung cấp phương thức `.to_dict()` trả về `{"error_code", "message", "details"}`:

| Lớp ngoại lệ | `error_code` | Ngữ cảnh phát sinh |
|---|---|---|
| `ValidationError` | `UIP_VALIDATION_ERROR` | Dữ liệu đầu vào sai định dạng |
| `InvalidStateTransitionError` | `INVALID_STATE_TRANSITION` | Chuyển đổi trạng thái không hợp lệ |
| `InvalidPluginTransitionError` | `INVALID_PLUGIN_STATE_TRANSITION` | Sai đồ thị vòng đời 8 bước của Plugin |
| `InvalidPipelineTransitionError` | `INVALID_PIPELINE_STATE_TRANSITION` | Sai đồ thị vòng đời 6 bước của Pipeline |
| `InvalidJobTransitionError` | `INVALID_JOB_STATE_TRANSITION` | Sai đồ thị vòng đời 7 bước của ExecutionJob |
| `PluginValidationError` | `PLUGIN_VALIDATION_ERROR` | `PluginManifest` sai hoặc lệch `api_version` |
| `PluginNotApprovedError` | `PLUGIN_NOT_APPROVED` | Thực thi Plugin chưa qua `APPROVED -> ENABLED` |
| `IntegrityVerificationError` | `ARTIFACT_INTEGRITY_ERROR` | Mã băm SHA-256 artifact không khớp |
| `ConnectorConfigError` | `INVALID_CONNECTOR_CONFIG` | Cấu hình đầu nối không hợp lệ |
| `ConnectionVerificationError` | `CONNECTION_VERIFICATION_FAILED` | Kiểm tra kết nối thất bại |
| `EngineCapabilityMismatchError` | `ENGINE_CAPABILITY_MISMATCH` | Engine/Connector không đáp ứng năng lực |
| `EngineExecutionError` | `ENGINE_EXECUTION_ERROR` | Lỗi trong quá trình triển khai/chạy engine |
| `SecretResolutionError` | `SECRET_RESOLUTION_FAILED` | Không tìm thấy hoặc không có quyền đọc secret |
| `TenantAccessDeniedError` | `TENANT_ACCESS_DENIED` | Vi phạm ranh giới truy cập đa người thuê |
