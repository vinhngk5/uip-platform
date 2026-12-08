# Trừu Tượng Hóa Engine & Tích Hợp Obsei 1.x

> **Trạng thái:** Đã kiểm chứng `obsei==1.1.1` tại **Phase 0** và triển khai hoàn chỉnh trong `packages/uip-engine-obsei` tại **Phase 3**.

## 1. Hợp đồng `EngineAdapter` & Ma trận Tương thích

Để giữ `packages/uip-core` trung lập hoàn toàn với bộ máy thực thi, `uip-core` định nghĩa giao diện trừu tượng `EngineAdapter` (và hợp đồng bổ trợ `CapabilityNegotiator`):

- **`engine_type`**: Định danh engine (ví dụ `"obsei"`, `"mock"`).
- **`capabilities()`**: Tập năng lực engine hỗ trợ (PII redaction, routing có điều kiện, incremental cursor, local/remote LLM enrichment, encrypted store, ephemeral diagnostics).
- **`validate_definition(pipeline)`**: Xác thực tính tương thích giữa `PipelineDefinition` và năng lực engine trước khi triển khai.
- **`deploy(pipeline, runtime_config)`**: Tạo đặc tả thực thi cho engine (với Obsei là tạo `obsei.yaml` hợp lệ).
- **`submit_execution(job, runtime_context)`**: Thực thi pipeline qua `RuntimeManager` hoặc adapter.
- **`get_execution_status(execution_id)`**, **`cancel_execution(execution_id)`**, **`health_check()`**.

### Cơ chế Thương lượng Năng lực (Capability Negotiation)

Trước khi triển khai hoặc chạy `PipelineDefinition`, Control Plane / Engine Registry đối chiếu **Ma trận Tương thích** giữa:
1. Yêu cầu của `PipelineDefinition` (`engine_requirements`, danh sách `ConnectorDefinition` với `supported_engines` và `ConnectorCapability`).
2. Năng lực của `ExecutionEngine` (`obsei`, `mock`) và danh sách plugin đã `ENABLED` trong `Runtime` image.
Nếu không khớp, hệ thống từ chối sớm với mã lỗi `ENGINE_CAPABILITY_MISMATCH` và thông báo Tiếng Việt rõ ràng.

---

## 2. Kết quả Kiểm chứng Thực tế Gói `obsei` (`1.1.1`)

Tại Phase 0, gói `obsei==1.1.1` (cùng `duckdb==1.5.6`, `pydantic==2.14.4`) đã được cài đặt thật qua `uv` và introspect trực tiếp:

### 2.1. Các Module & Hợp đồng Nội bộ Đã Xác Minh

- **CLI Commands (`uv run obsei --help`):** `version`, `doctor`, `schema`, `forget`, `audit`, `export`, `init`, `run`, `try`, `mcp`, `serve`, `themes`, `ask`, `eval`, `reprocess`, `correct`, `studio`, `demo`, `integrations`, `add`, `check`, `alerts`, `approvals`, `models`, `plugin`.
- **Cấu trúc cấu hình `obsei.yaml` (`obsei.config.ObseiConfig`):**
  - `version: 1` (bắt buộc bằng `1`).
  - `store`: `StoreConfig(path="obsei.duckdb", unencrypted=False)`.
  - `privacy`: `PrivacyConfig(redact=True, regions=..., names=...)`.
  - `egress`: `EgressPolicy(mode="air_gapped" | "private" | "hybrid", allowed_hosts=...)`.
  - `llms`: `dict[str, LlmEndpoint]` hỗ trợ `api` kiểu `"openai"`, `"decision"` hoặc `"local"`.
  - `plugins`: danh sách entry point thuộc nhóm `"obsei.plugins"` được phép nạp.
  - `pipelines`: danh sách `PipelineConfig` gồm `name`, `sources` (`SourceEntry`), `enrichers` (`PluginSpec`), `sinks` (`SinkEntry`), `route` (`RouteRule` với `when`/`sinks`, `review`, `default`), `batch_size`, `every_minutes`.
  - `alerts`, `themes`, `access`, `ask_llm`, `ask_judge`.
  - **Quy tắc secret trong `obsei.yaml`:** Tuyệt đối không ghi secret thô vào `obsei.yaml`; các plugin dùng trường `*_env` trỏ tới biến môi trường (hoặc `.obsei/secrets.env` bên cạnh).
- **Biến môi trường cốt lõi đã xác minh:**
  - `OBSEI_DB_KEY` (`MIN_KEY_LENGTH = 16`): khóa mã hóa DuckDB khi chạy lệnh `ATTACH '<path>' AS obsei (ENCRYPTION_KEY '...')`. Nếu không có khóa và không đặt `store.unencrypted: true`, Obsei từ chối mở kho (`StoreError`).
  - `OBSEI_PSEUDONYM_SALT` (`MIN_SALT_BYTES = 16`): salt HMAC-SHA256 để ẩn danh hóa tác giả thành dạng `psn_<32 hex>` (`obsei.privacy.pseudonym.pseudonymize`).
  - `OBSEI_EGRESS_MODE` (`air_gapped` mặc định, `private`, `hybrid`) và `OBSEI_EGRESS_ALLOW` (danh sách host cho phép phân cách bởi dấu phẩy khi ở chế độ `private`).
  - `OBSEI_DUCKDB_EXTENSIONS`: thư mục chứa DuckDB extensions (`httpfs`, crypto) cài sẵn cho môi trường air-gapped.
  - `OBSEI_CONFIG` và `OBSEI_DB`: ghi đè đường dẫn `obsei.yaml` và tệp DuckDB trong CLI.
- **Dữ liệu & Giao thức nội bộ (`obsei.core`):**
  - `obsei.core.record.Record`: gồm `id` (`rec_<32 hex>`), `source: SourceRef` (`type`, `instance`, `native_id`, `url`), `text`, `created_at` (bắt buộc timezone-aware), `fetched_at`, `author: Author | None` (`pseudonym`, `locale`), `rating`, `lang`, `context`, `enrichments`, `content_hash`, `purpose`, `schema_version = "0.1"`.
  - Các `Protocol` cốt lõi: `Source` (`fetch(cursor)`), `Enricher` (`enrich(batch)`), `Sink` (`send(batch) -> SinkResult`), `Verifies` (`verify()`), `Binds`, `Drops`, `Alerts`, `ReportsErrors`, `OpensIssues`.
  - Hệ thống mở rộng riêng của Obsei: `obsei.core.registry.Registry` nạp từ entry-point group `"obsei.plugins"` với hook `register(registry: Registry) -> None`.
- **Tích hợp tích hợp sẵn (`uv run obsei integrations`):**
  - Nguồn (Sources): `csv`, `jsonl`, `filedrop`, `rest`, `webhook`, `sql`, `mcp`, `rss`, `imap`, `github_issues`, `hackernews`, `bluesky`, `youtube`, `appstore`, `appstoreconnect`, `playstore`, `freshdesk`, `gong`, `intercom`, `zendesk`.
  - Làm giàu (Enrichers): `classify`, `filter`.
  - Đích (Sinks): `webhook`, `sql`, `parquet`, `slack`, `jira`, `linear`, `github_issues`, `notify`.

### 2.2. Lưu ý Quan trọng về Kiến trúc `obsei==1.1.1`

Tài liệu trong `obsei/store/duckdb_store.py` khẳng định rõ: *"Single-file DuckDB store, encrypted at rest by default. DuckDB allows one writer process."* Do đó, thiết kế cô lập mỗi runtime một thư mục dữ liệu riêng, một tệp `.duckdb` riêng và một khóa `OBSEI_DB_KEY` riêng là **bắt buộc về mặt vật lý** chứ không chỉ là khuyến nghị.

---

## 3. Thiết kế `ObseiEngineAdapter` & Cầu nối Dữ liệu

Gói `packages/uip-engine-obsei` triển khai `ObseiEngineAdapter(EngineAdapter)` làm cầu nối giữa UIP và Obsei 1.x:

```mermaid
flowchart LR
    UIPPipe["PipelineDefinition (UIP Core)"] -->|"Trình biên dịch"| ObseiCfg["ObseiConfig (obsei.yaml hợp lệ)"]
    UIPRec["IntegrationRecord (UIP)"] <-->|"RecordMapper hai chiều"| ObseiRec["obsei.core.record.Record"]
    UIPConn["UIP SourceConnector / SinkConnector"] <-->|"Bridge Factory (obsei.plugins)"| ObseiProto["obsei.core.protocols.Source / Sink"]
    Secrets["SecretProvider"] -->|"Cấp OBSEI_DB_KEY, OBSEI_PSEUDONYM_SALT & *_env"| RuntimeEnv["Isolated Runtime Dir (/var/lib/uip/runtimes/<id>)"]
    ObseiCfg --> RuntimeEnv
    RuntimeEnv -->|"Single-Writer"| DuckDB["Encrypted DuckDB (.duckdb riêng)"]
```

### Nguyên tắc Ánh xạ & Vận hành

1. **Ánh xạ `IntegrationRecord <-> obsei.core.record.Record`:**
   - `IntegrationRecord.payload` được ánh xạ sang `Record.text` / `Record.context` / `Record.rating` / `Record.lang` mà **không làm mất dữ liệu gốc** (bảo toàn thông tin phụ trong `context` hoặc metadata của UIP khi đi qua cầu nối).
   - `IntegrationRecord.source_id` + `external_id` ánh xạ sang `SourceRef(type=..., instance=..., native_id=...)`.
   - Khi nhận phản hồi từ `obsei.core.record.Record`, các `enrichments` của Obsei được giữ nguyên trong `IntegrationRecord.metadata["obsei_enrichments"]` để phục vụ định tuyến và kiểm toán.
2. **Hai chế độ thực thi hỗ trợ:**
   - **Native Obsei Pipeline:** Sử dụng trực tiếp các source/enricher/sink sẵn có của Obsei 1.x (ví dụ `classify`, `filter`, `privacy.redact`, `themes`).
   - **UIP Connector Bridge Pipeline:** Bọc các `SourceConnector` / `SinkConnector` viết theo `uip-plugin-sdk` thành factory tương thích `obsei.core.protocols.Source` / `Sink` để chạy bên trong pipeline Obsei.
3. **Quản lý Khóa & Thư mục DuckDB:**
   - Mỗi lần thực thi tạo một thư mục cô lập riêng; `StoreConfig.path` trỏ vào `<runtime_data_dir>/obsei.duckdb`.
   - `OBSEI_DB_KEY` và `OBSEI_PSEUDONYM_SALT` (tối thiểu 16 ký tự/bytes) được nạp từ `SecretProvider` vào môi trường runtime cô lập, không ghi ra `obsei.yaml` hay logs.
   - `OBSEI_EGRESS_MODE` được thiết lập tường minh theo chính sách bảo mật của Tenant (`air_gapped` mặc định nếu không khai báo outbound allowlist).

---

## 4. Thiết kế `MockEngineAdapter`

Song song với `ObseiEngineAdapter`, `MockEngineAdapter` triển khai cùng hợp đồng `EngineAdapter` bằng thuần Python trong bộ nhớ:

- Chấp nhận tập `ConnectorCapability` cấu hình được để kiểm thử các tình huống tương thích và từ chối năng lực (`ENGINE_CAPABILITY_MISMATCH`).
- Cho phép mô phỏng thành công, lỗi tạm thời (kiểm tra retry), lỗi vĩnh viễn và kiểm tra toàn bộ luồng `PipelineDefinition -> ExecutionJob -> SinkConnector` trong CI mà không cần cài đặt DuckDB/Obsei hay kết nối mạng.
- Chứng minh bất kỳ bộ máy mới nào trong tương lai (ví dụ Spark/Flink hoặc LLM-native runner) đều có thể tích hợp bằng cách triển khai `EngineAdapter` mà không chạm vào `uip-core` hay các plugin hiện có.

---

## 5. Ánh xạ Triển khai `packages/uip-engine-obsei` (Phase 3)

| Thành phần | Module | Trách nhiệm thực thi |
|---|---|---|
| `EngineRegistry`, `CompatibilityMatrix` | `uip_engine_obsei.registry` | Đăng ký engine, kiểm tra tương thích & ma trận năng lực. |
| `FieldMappingTransform`, `FilterTransform`, `MetadataEnrichmentTransform`, `ConditionalMultiSinkRouter` | `uip_engine_obsei.transforms` | Các bước chuyển đổi & định tuyến đa đích tuân thủ `TransformationStep` / `Router`. |
| `integration_record_to_obsei_record`, `obsei_record_to_integration_record`, `compile_obsei_config` | `uip_engine_obsei.mappers` | Ánh xạ hai chiều không mất dữ liệu & biên dịch `ObseiConfig` hợp lệ. |
| `UipSourceToObseiBridge`, `UipSinkToObseiBridge`, `ObseiPluginBridge` | `uip_engine_obsei.bridge` | Cầu nối UIP connectors sang `obsei.core.protocols.Source`/`Sink` & `Registry` cô lập. |
| `ObseiEngineAdapter` | `uip_engine_obsei.obsei_adapter` | Thực thi `obsei.pipeline.run`, cô lập thư mục + DuckDB single-writer + `OBSEI_DB_KEY` + PII redaction. |
| `MockEngineAdapter` | `uip_engine_obsei.mock_adapter` | Engine giả lập thay thế hoàn toàn Obsei không sửa `uip-core` hay connectors. |
