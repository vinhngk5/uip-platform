# Hướng Dẫn Phát Triển Plugin Độc Lập

> **Trạng thái:** Đã hoàn thiện hướng dẫn thực hành theo chuẩn **Phase 2**.

## 1. Cấu trúc Một Gói Plugin Wheel

Mỗi plugin của UIP được đóng gói như một Python package độc lập (tạo được `.whl`) và **tuyệt đối không** sửa đổi `packages/uip-core`:

```text
plugins/<ten-goi-plugin>/
├── pyproject.toml                  # Khai báo [project.entry-points."uip.plugins"]
├── README.md                       # Tài liệu Tiếng Việt
├── src/<ten_module>/
│   ├── __init__.py
│   ├── py.typed
│   ├── schemas.py                  # Pydantic v2 config schemas (extra="forbid")
│   ├── plugin.py                   # PLUGIN_MANIFEST và hàm register_plugin() -> PluginPackage
│   └── connectors/                 # Triển khai SourceConnector / SinkConnector
└── tests/
    ├── test_<ten>_manifest.py      # Lưu ý dùng tên tệp duy nhất trong toàn monorepo
    └── test_<ten>_contracts.py     # Kế thừa SourceContractTestSuite / SinkContractTestSuite
```

### Khai báo `pyproject.toml` tối thiểu

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "uip-plugin-my-connector"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["uip-plugin-sdk"]

[project.entry-points."uip.plugins"]
my-connector = "uip_plugin_my_connector.plugin:register_plugin"
```

---

## 2. Đăng ký, Tính Hash SHA-256 & Quy trình Phê duyệt

1. **Build wheel & tính SHA-256:**
   ```bash
   uv build --package uip-plugin-my-connector --out-dir dist
   ```
   Dùng `compute_file_sha256("dist/uip_plugin_my_connector-0.1.0-py3-none-any.whl")` để lấy mã băm 64 ký tự.
2. **Tuân thủ vòng đời 8 trạng thái qua `PluginRegistry`:**
   - `register_package(...)` -> `DISCOVERED`
   - `validate_version(...)` -> `VALIDATED` (kiểm tra `api_version` và factories)
   - `approve_version(..., actor_id=..., expected_sha256=...)` -> `APPROVED`
   - `install_version(...)` -> `INSTALLED` (đăng ký `ConnectorDefinition`, chưa cho phép chạy)
   - `enable_version(...)` -> `ENABLED` (mới cho phép `instantiate_source`/`instantiate_sink`)
3. **Kiểm chứng ranh giới kiến trúc:** Chạy `uv run pytest tests/architecture` để bảo đảm plugin không import `control_plane`, `data_plane`, `uip_engine_obsei` hay `obsei`.
