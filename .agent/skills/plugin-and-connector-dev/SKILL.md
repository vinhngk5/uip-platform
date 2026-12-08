---
name: plugin-and-connector-dev
description: >-
  Hướng dẫn đóng gói Plugin dạng Python wheel với entry points, validate PluginManifest bằng Pydantic,
  quản lý vòng đời 8 trạng thái và chạy bộ ConnectorContractTestSuite. Kích hoạt ở Phase 2 và khi thêm connector mới.
---

# Kỹ Năng: Phát Triển Plugin & Connector Độc Lập

## 1. Cấu trúc một gói Plugin chuẩn

Mỗi plugin phải đóng gói như một Python package độc lập (build được thành `.whl`) mà **không yêu cầu chỉnh sửa `uip-core`**:

```text
plugins/<plugin-package-name>/
├── pyproject.toml              # Khai báo [project.entry-points."uip.plugins"]
├── README.md                   # Tài liệu Tiếng Việt về plugin và cấu hình
├── src/<pkg_name>/
│   ├── manifest.py / manifest.yaml
│   ├── connectors/             # Triển khai SourceConnector / SinkConnector
│   └── schemas.py              # Pydantic config schemas có version
└── tests/
    ├── test_manifest.py
    └── test_connector_contracts.py
```

## 2. Yêu cầu bắt buộc của `PluginManifest` & Vòng đời

- Manifest phải được validate bằng Pydantic v2 trong `uip-core`: kiểm tra `plugin_id`, `version` (SemVer), `api_version`, `entry_point`, `connector_definitions`, `supported_engines`, `required_capabilities`, `required_permissions`, `compatibility`.
- Vòng đời 8 trạng thái hợp lệ:
  `DISCOVERED -> VALIDATED -> APPROVED -> INSTALLED -> ENABLED -> DISABLED -> DEPRECATED -> REMOVED`
  - Chỉ `Platform Admin` mới có quyền phê duyệt (`APPROVED`) và kiểm tra hash SHA-256 của artifact.
  - Cài đặt (`INSTALLED`) và kích hoạt (`ENABLED`) là hai bước tách biệt.

## 3. Bộ kiểm thử hợp đồng Connector (`ConnectorContractTestSuite`)

Mọi `SourceConnector` và `SinkConnector` mới bắt buộc kế thừa và vượt qua bộ test hợp đồng dùng chung:
- Cấu hình hợp lệ -> `validate_config()` thành công.
- Cấu hình sai / thiếu trường bắt buộc / URL nguy hiểm (SSRF) -> báo lỗi chuẩn hóa, không crash không kiểm soát.
- Khai báo `capabilities()` trung thực (không giả mạo hỗ trợ pagination/incremental/idempotency nếu chưa triển khai).
- Nếu có `BATCH_WRITE` hoặc `IDEMPOTENT_DELIVERY`, kiểm tra hành vi gửi lặp với `idempotency_key`.
- Nếu có `PAGINATION` hoặc `INCREMENTAL_SYNC`, kiểm tra `cursor` và tính tiếp tục (resumable state).
