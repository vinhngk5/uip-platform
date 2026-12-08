# Thiết Kế Hệ Thống Plugin (Plugin System)

> **Trạng thái:** Đã hoàn thiện thiết kế nền tảng tại **Phase 0** và triển khai hoàn chỉnh trong `uip-plugin-sdk` tại **Phase 2**.

## 1. Đóng gói Wheel & Entry Points (`uip.plugins`)

Mỗi plugin trong UIP là một gói Python độc lập được phân phối dưới dạng **Python Wheel (`.whl`)**, tuyệt đối không yêu cầu sửa đổi mã nguồn `uip-core` khi thêm hoặc cập nhật plugin.

### Cấu trúc chuẩn của một gói Plugin

```text
plugins/uip-plugin-builtin-core/
├── pyproject.toml                  # Khai báo entry-points."uip.plugins"
├── README.md                       # Tài liệu Tiếng Việt của plugin
├── src/
│   └── uip_plugin_builtin_core/
│       ├── __init__.py
│       ├── plugin.py               # Hàm trả về PluginManifest & factory tạo connector
│       ├── schemas/                # Các Pydantic v2 schema cho cấu hình connector
│       └── connectors/             # SourceConnector / SinkConnector cụ thể
└── tests/
    └── test_contract.py            # Kế thừa ConnectorContractTestSuite từ uip-plugin-sdk
```

### Khai báo Discovery qua Entry Points

Trong `pyproject.toml` của plugin:

```toml
[project.entry-points."uip.plugins"]
builtin-core = "uip_plugin_builtin_core.plugin:register_plugin"
```

Cơ chế phát hiện plugin (`PluginDiscovery`) chỉ đọc metadata và `PluginManifest` trong môi trường an toàn/được kiểm soát; Control Plane không bao giờ tự động nạp tùy ý file `.whl` do người dùng tải lên để chạy trong tiến trình FastAPI.

---

## 2. Đặc tả `PluginManifest` (Pydantic v2)

`PluginManifest` được định nghĩa và xác thực trực tiếp trong `uip-core` bằng Pydantic v2 (`extra="forbid"` để từ chối trường lạ):

| Trường | Kiểu dữ liệu | Ý nghĩa |
|---|---|---|
| `plugin_id` | `str` (slug duy nhất) | Mã định danh plugin (ví dụ: `uip.builtin.core`). |
| `name` | `str` | Tên hiển thị Tiếng Việt (ví dụ: `Bộ đầu nối lõi UIP`). |
| `version` | `str` (SemVer) | Phiên bản gói plugin (ví dụ: `0.1.0`). |
| `api_version` | `str` (SemVer constraint) | Phiên bản hợp đồng `uip-core` / `uip-plugin-sdk` tương thích. |
| `description` | `str` | Mô tả chức năng bằng Tiếng Việt. |
| `author` | `str` | Tác giả hoặc tổ chức phát hành. |
| `entry_point` | `str` | Đường dẫn entry point chuẩn Python (`module:callable`). |
| `dependencies` | `list[str]` | Danh sách phụ thuộc Python đã ghim phạm vi phiên bản. |
| `connector_definitions` | `list[ConnectorDefinitionSpec]` | Danh sách đầu nối nguồn/đích kèm JSON Schema cấu hình & `ConnectorCapability`. |
| `supported_engines` | `list[str]` | Các engine tương thích (ví dụ: `["obsei", "mock"]`). |
| `required_capabilities` | `list[str]` | Năng lực nền tảng/engine yêu cầu. |
| `required_permissions` | `list[str]` | Quyền hệ thống tối thiểu cần cấp (ví dụ: outbound HTTP, đọc file workspace). |
| `documentation` | `PluginDocumentation` | Đường dẫn hoặc nội dung hướng dẫn Tiếng Việt. |
| `compatibility` | `CompatibilitySpec` | Ràng buộc phiên bản Python, `uip-core` min/max. |

---

## 3. Vòng Đời Plugin 8 Trạng Thái (Plugin Lifecycle Diagram)

Hệ thống áp dụng máy trạng thái chặt chẽ gồm **8 trạng thái**, tách biệt rõ ràng hành động **Cài đặt (`INSTALLED`)** (đưa artifact vào registry/runtime image) và **Kích hoạt (`ENABLED`)** (cho phép tenant/pipeline sử dụng):

```mermaid
stateDiagram-v2
    [*] --> DISCOVERED : "Phát hiện artifact / entry point mới"
    DISCOVERED --> VALIDATED : "Kiểm tra manifest Pydantic, SHA-256 & api_version"
    VALIDATED --> APPROVED : "Platform Admin phê duyệt bảo mật"
    APPROVED --> INSTALLED : "Đóng gói/cài đặt vào Runtime Image cho phép"
    INSTALLED --> ENABLED : "Kích hoạt cho phép sử dụng trong Pipeline"
    ENABLED --> DISABLED : "Tạm vô hiệu hóa không nhận Job mới"
    DISABLED --> ENABLED : "Kích hoạt lại"
    DISABLED --> DEPRECATED : "Đánh dấu lỗi thời (chỉ duy trì tương thích cũ)"
    INSTALLED --> DEPRECATED : "Đánh dấu lỗi thời trước khi kích hoạt"
    DEPRECATED --> REMOVED : "Gỡ bỏ hoàn toàn khỏi Registry"
    VALIDATED --> REMOVED : "Từ chối & xóa bỏ"
```

### Ràng buộc Chuyển đổi Bắt buộc

- Mọi chuyển đổi trạng thái không nằm trong đồ thị trên đều phải ném ngoại lệ `InvalidPluginTransitionError` (`error_code = "INVALID_PLUGIN_STATE_TRANSITION"`).
- Chỉ các `PluginVersion` đã đi qua chuỗi `APPROVED -> INSTALLED -> ENABLED` mới được phép tạo `ConnectorInstance` mới hoặc thực thi trong Data Plane.

---

## 4. Chính sách Phê duyệt, Toàn vẹn SHA-256 & Cô lập Thực thi

1. **Kiểm tra Toàn vẹn Artifact (SHA-256):** Mọi gói wheel lưu trên MinIO/S3 phải được tính toán và lưu trữ `artifact_sha256`. Trước khi đóng gói vào Runtime Image hoặc nạp vào môi trường kiểm chứng, giá trị SHA-256 thực tế phải khớp tuyệt đối với bản ghi trong PostgreSQL.
2. **Phê duyệt Kép & Quét Phụ thuộc:** Trước khi `Platform Admin` chuyển trạng thái sang `APPROVED`, quy trình CI/CD hoặc bộ kiểm tra phải quét lỗ hổng phụ thuộc (`pip-audit`) và chạy bộ `ConnectorContractTestSuite`.
3. **Tách biệt với Registry nội bộ của Obsei:** UIP Plugin Registry quản lý vòng đời plugin của nền tảng UIP và kết nối với Obsei thông qua lớp cầu nối trong `uip-engine-obsei`, **không** trộn lẫn bảng trạng thái của UIP với cơ chế đăng ký nội bộ của Obsei.
4. **Cô lập Thực thi Tuyệt đối:** Control Plane không bao giờ thực thi mã plugin. Toàn bộ lời gọi `validate_config` (ở mức runtime), `verify_connection`, `read`, `write` diễn ra bên trong Data Plane hoặc container `uip-obsei-runtime` non-root.

---

## 5. Ánh xạ Triển khai trong `packages/uip-plugin-sdk` (Phase 2)

| Thành phần | Module | Trách nhiệm thực thi |
|---|---|---|
| `PluginPackage` | `uip_plugin_sdk.base` | Gói trả về từ entry point `uip.plugins` chứa `PluginManifest` và factory nguồn/đích. |
| `PluginDiscovery` | `uip_plugin_sdk.registry` | Khám phá gói qua `importlib.metadata.entry_points(group="uip.plugins")`. |
| `PluginRegistry` | `uip_plugin_sdk.registry` | Quản lý đăng ký, `validate_manifest_compatibility`, máy trạng thái 8 bước, chặn plugin chưa `ENABLED` (`PluginNotApprovedError`). |
| `compute_file_sha256` / `verify_artifact_sha256` | `uip_plugin_sdk.registry` | Tính và đối chiếu mã băm SHA-256 của tệp `.whl` (`IntegrityVerificationError`). |
