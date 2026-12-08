# Mô Hình Miền Nghiệp Vụ (Domain Model)

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0** và cập nhật ánh xạ mã nguồn `uip-core` tại **Phase 1**.

## 1. Sơ đồ Quan hệ Thực thể Miền (Domain Model Diagram)

Toàn bộ miền nghiệp vụ của UIP gồm **19 thực thể cốt lõi**, tách rạch ròi quyền sở hữu theo ngữ cảnh đa người thuê (`Tenant` -> `Workspace`) và tách biệt bản mô tả kỹ thuật (`ConnectorDefinition`) khỏi cấu hình kết nối tái sử dụng (`Connection`) và đầu vào/đầu ra trong pipeline (`ConnectorInstance`).

```mermaid
erDiagram
    Tenant ||--o{ Workspace : "sở hữu"
    Tenant ||--o{ User : "thuộc về"
    Tenant ||--o{ Role : "định nghĩa"
    Role }o--o{ Permission : "gồm các quyền"
    User }o--o{ Role : "được gán"
    Tenant ||--o{ SecretReference : "cô lập bí mật"
    Tenant ||--o{ AuditEvent : "ghi nhận kiểm toán"

    Plugin ||--o{ PluginVersion : "có nhiều phiên bản"
    PluginVersion ||--o{ ConnectorDefinition : "cung cấp"

    Workspace ||--o{ Connection : "quản lý kết nối"
    Connection }o--o| SecretReference : "tham chiếu"
    ConnectorDefinition ||--o{ ConnectorInstance : "được cấu hình thành"
    Connection ||--o{ ConnectorInstance : "cung cấp endpoint/bí mật"

    Workspace ||--o{ PipelineDefinition : "sở hữu"
    PipelineDefinition ||--o{ ConnectorInstance : "chứa các đầu vào/ra"
    ExecutionEngine ||--o{ PipelineDefinition : "thực thi"
    ExecutionEngine ||--o{ Runtime : "chạy trên image"

    PipelineDefinition ||--o{ ExecutionJob : "sinh tác vụ (gắn pipeline_version)"
    ExecutionJob ||--o{ ExecutionAttempt : "gồm các lần thử"
    Worker ||--o{ ExecutionAttempt : "điều phối"
    Runtime ||--o{ ExecutionAttempt : "cô lập thực thi"

    ConnectorInstance ||--o{ IntegrationRecord : "tạo/nhận bản ghi"
    Connection ||--o{ IntegrationRecord : "gắn connection_id hiệu lực"
```

---

## 2. Phân định Quyền Sở Hữu & Ranh Giới 3 Thực Thể Dễ Nhầm Lẫn

| Thực thể | Phạm vi sở hữu | Vai trò & Dữ liệu chứa | Đường dẫn API |
|---|---|---|---|
| **`ConnectorDefinition`** | Cấp Platform (đọc từ `PluginVersion`) | Bản mô tả kỹ thuật chỉ đọc do Plugin cung cấp: `connector_id`, `name`, `version`, `direction` (`SOURCE`/`SINK`), `capabilities`, `configuration_schema` (JSON Schema), `authentication_types`, `supported_engines`. | `/api/v1/connectors` |
| **`Connection`** | Cấp `Workspace` (thuộc `Tenant`) | Cấu hình kết nối tái sử dụng giữa nhiều pipeline: endpoint/base URL, tham số kết nối dùng chung không nhạy cảm và tham chiếu `SecretReference` (tuyệt đối không lưu secret thô). Hỗ trợ thao tác `verify_connection`. | `/api/v1/connections` |
| **`ConnectorInstance`** | Cấp `PipelineDefinition` (thuộc `Workspace`) | Một đầu vào hoặc đầu ra cụ thể trong Pipeline: tham chiếu `ConnectorDefinition` + tùy chọn `Connection` (hoặc cấu hình cục bộ không cần secret), tham số đọc/ghi riêng (ví dụ: đường dẫn endpoint con, query, batch size, chế độ incremental). | Thuộc `/api/v1/pipelines` & `/api/v1/connectors/instances` |

> [!IMPORTANT]
> Khi tạo `IntegrationRecord`, trường `connection_id` tham chiếu tới `Connection.id` (nếu `ConnectorInstance` có gắn `Connection`) hoặc định danh kết nối hiệu lực của lần chạy để đảm bảo khả năng truy vết nguồn gốc dữ liệu.

---

## 3. Danh mục 19 Thực Thể Cốt Lõi & Nhóm Trách Nhiệm

1. **Đa người thuê & Định danh (Multi-Tenancy & IAM):**
   - `Tenant`: Đơn vị cô lập dữ liệu cao nhất (gắn `tenant_id` bắt buộc cho PostgreSQL RLS và quota).
   - `Workspace`: Không gian làm việc logic thuộc một `Tenant` để gom nhóm kết nối và pipeline.
   - `User`: Danh tính người dùng/tài khoản dịch vụ (gắn `oidc_sub` hoặc API key hash).
   - `Role` & `Permission`: Cơ chế RBAC (`Platform Admin`, `Tenant Admin`, `Developer`, `Operator`, `Viewer` và vai trò tùy chỉnh).
2. **Hệ thống Plugin & Đầu nối:**
   - `Plugin`: Định danh plugin duy nhất (`plugin_id`, tác giả, mô tả).
   - `PluginVersion`: Một phiên bản wheel cụ thể, mã băm `sha256`, `api_version`, trạng thái vòng đời 8 bước.
   - `ConnectorDefinition`: Đặc tả kỹ thuật đầu nối do `PluginVersion` công bố.
   - `Connection`: Kết nối tái sử dụng cấp Workspace kèm `SecretReference`.
   - `ConnectorInstance`: Cấu hình đầu vào/đầu ra cụ thể trong Pipeline.
   - `SecretReference`: Con trỏ tới bí mật nằm trong `SecretProvider` (`provider`, `secret_key`, `version`).
3. **Pipeline, Engine & Dữ liệu Chuẩn:**
   - `PipelineDefinition`: Định nghĩa pipeline trung lập với engine (`inputs`, `transformations`, `processing`, `outputs`, `routing`, `engine_requirements`, `engine_extensions`, `version`).
   - `ExecutionEngine`: Khai báo engine (`obsei`, `mock`) cùng `capabilities` và ma trận tương thích.
   - `IntegrationRecord`: Bản ghi dữ liệu chuẩn hóa (`id`, `tenant_id`, `workspace_id`, `connection_id`, `source_id`, `external_id`, `event_type`, `event_time`, `ingested_at`, `payload`, `schema_version`, `metadata`, `trace_id`, `artifact_ref`).
4. **Thực thi Phân tán & Kiểm toán:**
   - `Runtime`: Phiên bản runtime image được phép chạy (repository, tag, `image_digest` SHA-256, CPU/RAM limits).
   - `Worker`: Tiến trình Data Plane đăng ký và gửi heartbeat.
   - `ExecutionJob`: Tác vụ chạy pipeline, gắn cứng `pipeline_version` và `idempotency_key`.
   - `ExecutionAttempt`: Từng lần thử/thử lại của một `ExecutionJob`, lưu mã thoát, lỗi và đường dẫn log.
   - `AuditEvent`: Nhật ký kiểm toán bất biến ghi lại `actor_id`, `tenant_id`, `resource`, `action`, `result`, `timestamp`.

---

## 4. Máy Trạng Thái Nghiệp Vụ Quan Trọng

### 4.1. Vòng đời `PipelineDefinition`

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> VALIDATED : "Kiểm tra hợp lệ cấu hình & tương thích Engine"
    VALIDATED --> DEPLOYED : "Triển khai cấu hình lên Data Plane"
    DEPLOYED --> ACTIVE : "Kích hoạt sẵn sàng nhận Job"
    ACTIVE --> PAUSED : "Tạm dừng chạy"
    PAUSED --> ACTIVE : "Kích hoạt lại"
    PAUSED --> RETIRED : "Ngừng sử dụng vĩnh viễn"
    ACTIVE --> RETIRED : "Ngừng sử dụng vĩnh viễn"
    DRAFT --> RETIRED : "Hủy bỏ bản nháp"
```

### 4.2. Vòng đời `ExecutionJob`

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> QUEUED : "Outbox Relay đẩy sang Celery/Redis"
    QUEUED --> RUNNING : "Worker tiếp nhận & khởi chạy Runtime"
    RUNNING --> SUCCEEDED : "Hoàn tất thành công"
    RUNNING --> RETRYING : "Lỗi tạm thời (chờ backoff + jitter)"
    RETRYING --> QUEUED : "Đưa lại vào hàng đợi cho Attempt mới"
    RUNNING --> FAILED : "Lỗi vĩnh viễn hoặc vượt quá max_retries"
    CREATED --> CANCELLED : "Người dùng hủy trước khi chạy"
    QUEUED --> CANCELLED : "Người dùng hủy trong hàng đợi"
    RUNNING --> CANCELLED : "Gửi tín hiệu dừng êm Runtime"
```

---

## 5. Ánh xạ 19 Thực thể sang Mã nguồn `packages/uip-core` (Phase 1)

| Thực thể | Lớp Pydantic | Module trong `uip_core` | Kiểm thử xác minh |
|---|---|---|---|
| `Tenant` | `Tenant` | `uip_core.entities` | `test_entities_and_records.py` |
| `Workspace` | `Workspace` | `uip_core.entities` | `test_entities_and_records.py` |
| `Permission` | `Permission` | `uip_core.entities` | `test_entities_and_records.py` |
| `Role` | `Role` | `uip_core.entities` | `test_entities_and_records.py` |
| `User` | `User` | `uip_core.entities` | `test_entities_and_records.py` |
| `Plugin` | `Plugin` | `uip_core.entities` | `test_entities_and_records.py` |
| `PluginVersion` | `PluginVersion` (kèm `transition_to`) | `uip_core.entities` | `test_entities_and_records.py`, `test_state_machines.py` |
| `ConnectorDefinition` | `ConnectorDefinition` | `uip_core.entities` | `test_entities_and_records.py`, `test_contracts_and_capabilities.py` |
| `SecretReference` | `SecretReference` | `uip_core.entities` | `test_entities_and_records.py` |
| `Connection` | `Connection` | `uip_core.entities` | `test_entities_and_records.py` |
| `ConnectorInstance` | `ConnectorInstance` | `uip_core.entities` | `test_entities_and_records.py` |
| `PipelineDefinition` | `PipelineDefinition` (kèm `transition_to`) | `uip_core.entities` | `test_entities_and_records.py`, `test_state_machines.py` |
| `ExecutionEngine` | `ExecutionEngine` | `uip_core.entities` | `test_entities_and_records.py`, `test_contracts_and_capabilities.py` |
| `Runtime` | `Runtime` | `uip_core.entities` | `test_entities_and_records.py` |
| `Worker` | `Worker` | `uip_core.entities` | `test_entities_and_records.py` |
| `ExecutionJob` | `ExecutionJob` (kèm `transition_to`) | `uip_core.entities` | `test_entities_and_records.py`, `test_state_machines.py` |
| `ExecutionAttempt` | `ExecutionAttempt` | `uip_core.entities` | `test_entities_and_records.py` |
| `IntegrationRecord` | `IntegrationRecord` (+ `ArtifactReference`) | `uip_core.records` | `test_entities_and_records.py` |
| `AuditEvent` | `AuditEvent` | `uip_core.entities` | `test_entities_and_records.py` |
