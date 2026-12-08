"""Kiểm thử lược đồ `PluginManifest` và kiểm tra tương thích `api_version`."""

from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError
from uip_core import (
    CompatibilitySpec,
    ConnectorCapability,
    ConnectorDefinitionSpec,
    ConnectorDirection,
    PluginDocumentation,
    PluginManifest,
    PluginValidationError,
    validate_manifest_compatibility,
)


def _build_manifest_dict() -> dict[str, object]:
    """Trả về dữ liệu dict chuẩn cho `PluginManifest` để tái sử dụng trong các test."""
    return {
        "plugin_id": "uip.builtin.core",
        "name": "Bộ đầu nối lõi",
        "version": "0.1.0",
        "api_version": "1.0.0",
        "description": "Bộ đầu nối tích hợp cơ bản cho UIP.",
        "author": "UIP Platform",
        "entry_point": "uip_plugin_builtin_core.plugin:register_plugin",
        "dependencies": ["httpx>=0.27,<1.0"],
        "connector_definitions": [
            ConnectorDefinitionSpec(
                connector_id="csv-source",
                name="Đầu vào tệp CSV",
                version="0.1.0",
                direction=ConnectorDirection.SOURCE,
                capabilities=[ConnectorCapability.BATCH_READ],
                supported_engines=["obsei", "mock"],
            )
        ],
        "supported_engines": ["obsei", "mock"],
        "required_capabilities": ["BATCH_PROCESSING"],
        "required_permissions": ["workspace:read_file"],
        "documentation": PluginDocumentation(summary="Đọc tệp CSV theo lô."),
        "compatibility": CompatibilitySpec(
            min_python_version="3.11",
            min_core_api_version="1.0.0",
            max_core_api_version="1.9.9",
        ),
    }


def test_plugin_manifest_valid() -> None:
    """Xác nhận `PluginManifest` hợp lệ vượt qua kiểm tra tương thích mặc định."""
    manifest = PluginManifest.model_validate(_build_manifest_dict())
    validate_manifest_compatibility(manifest, core_api_version="1.2.0")
    assert manifest.plugin_id == "uip.builtin.core"
    assert len(manifest.connector_definitions) == 1


def test_plugin_manifest_forbids_extra_fields() -> None:
    """Đảm bảo `PluginManifest` cấu hình `extra='forbid'` để từ chối trường lạ."""
    raw = _build_manifest_dict()
    raw["unknown_field"] = "unexpected"
    with pytest.raises(PydanticValidationError):
        PluginManifest.model_validate(raw)


def test_plugin_manifest_rejects_invalid_entry_point() -> None:
    """Đảm bảo `entry_point` sai định dạng `module:callable` bị từ chối."""
    raw = _build_manifest_dict()
    raw["entry_point"] = "invalid_entry_point"
    with pytest.raises(PydanticValidationError):
        PluginManifest.model_validate(raw)


def test_manifest_compatibility_raises_vietnamese_error() -> None:
    """Đảm bảo lỗi không tương thích `api_version` mang `error_code` và thông báo Tiếng Việt."""
    raw = _build_manifest_dict()
    raw["api_version"] = "2.0.0"
    manifest = PluginManifest.model_validate(raw)

    with pytest.raises(PluginValidationError) as exc_info:
        validate_manifest_compatibility(manifest, core_api_version="1.0.0")

    err = exc_info.value
    assert err.error_code == "PLUGIN_VALIDATION_ERROR"
    assert "không tương thích" in err.message
