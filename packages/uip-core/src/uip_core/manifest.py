"""Đặc tả lược đồ `PluginManifest` (Pydantic v2) và kiểm tra tương thích `api_version`."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from uip_core.enums import ConnectorCapability, ConnectorDirection
from uip_core.exceptions import PluginValidationError

_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
_ENTRY_POINT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*$")
_CORE_API_VERSION = "1.0.0"


def _parse_semver(version: str) -> tuple[int, int, int]:
    """Phân tích chuỗi SemVer thành bộ ba `(major, minor, patch)`."""
    matched = _SEMVER_RE.fullmatch(version.strip())
    if matched is None:
        raise ValueError(f"Phiên bản '{version}' không đúng chuẩn SemVer (ví dụ: '1.0.0').")
    return int(matched.group(1)), int(matched.group(2)), int(matched.group(3))


class _StrictManifestModel(BaseModel):
    """Lớp cơ sở từ chối mọi trường không khai báo trong manifest plugin."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ConnectorDefinitionSpec(_StrictManifestModel):
    """Bản khai báo kỹ thuật của một đầu nối nằm trong `PluginManifest`."""

    connector_id: str = Field(
        pattern=r"^[a-z][a-z0-9-]*$",
        description="Mã định danh kỹ thuật duy nhất của đầu nối (ví dụ: 'rest-api-source').",
    )
    name: str = Field(min_length=1, description="Tên hiển thị Tiếng Việt của đầu nối.")
    version: str = Field(description="Phiên bản SemVer của đầu nối.")
    direction: ConnectorDirection = Field(description="Hướng dữ liệu: SOURCE hoặc SINK.")
    capabilities: list[ConnectorCapability] = Field(
        min_length=1,
        description="Danh sách năng lực mà đầu nối thực sự triển khai.",
    )
    configuration_schema: dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema cấu hình của đầu nối dùng để sinh form và validate.",
    )
    authentication_types: list[str] = Field(
        default_factory=list,
        description="Các phương thức xác thực hỗ trợ (ví dụ: 'none', 'api_key', 'bearer').",
    )
    supported_engines: list[str] = Field(
        min_length=1,
        description="Danh sách execution engine tương thích (ví dụ: ['obsei', 'mock']).",
    )

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: str) -> str:
        _parse_semver(value)
        return value


class PluginDocumentation(_StrictManifestModel):
    """Thông tin tài liệu hướng dẫn Tiếng Việt đi kèm gói Plugin."""

    summary: str = Field(min_length=1, description="Tóm tắt cách sử dụng plugin bằng Tiếng Việt.")
    readme_path: str = Field(
        default="README.md",
        min_length=1,
        description="Đường dẫn tương đối tới tài liệu hướng dẫn trong gói plugin.",
    )
    examples: list[str] = Field(
        default_factory=list,
        description="Danh sách ví dụ cấu hình minh họa.",
    )


class CompatibilitySpec(_StrictManifestModel):
    """Khai báo ràng buộc tương thích về phiên bản Python và `uip-core`."""

    min_python_version: str = Field(default="3.11", min_length=3)
    min_core_api_version: str = Field(default="1.0.0")
    max_core_api_version: str | None = Field(default=None)

    @field_validator("min_core_api_version")
    @classmethod
    def _validate_min_core(cls, value: str) -> str:
        _parse_semver(value)
        return value

    @field_validator("max_core_api_version")
    @classmethod
    def _validate_max_core(cls, value: str | None) -> str | None:
        if value is not None:
            _parse_semver(value)
        return value


class PluginManifest(_StrictManifestModel):
    """Bản khai báo chuẩn của một gói Plugin trong UIP, xác thực bằng Pydantic v2.

    Mục đích:
        Mô tả đầy đủ định danh, phiên bản, điểm vào (`entry_point`), phụ thuộc,
        danh sách đầu nối, năng lực yêu cầu, quyền cần cấp và tài liệu Tiếng Việt
        nhằm kiểm chứng an toàn trước khi phê duyệt hoặc đóng gói vào Runtime.
    """

    plugin_id: str = Field(
        pattern=r"^[a-z][a-z0-9.-]*$",
        description="Định danh duy nhất của plugin (ví dụ: 'uip.builtin.core').",
    )
    name: str = Field(min_length=1, description="Tên hiển thị Tiếng Việt của plugin.")
    version: str = Field(description="Phiên bản SemVer của gói plugin.")
    api_version: str = Field(description="Phiên bản hợp đồng API lõi mà plugin nhắm tới.")
    description: str = Field(min_length=1, description="Mô tả chi tiết plugin bằng Tiếng Việt.")
    author: str = Field(min_length=1, description="Tác giả hoặc đơn vị phát hành.")
    entry_point: str = Field(description="Điểm vào Python dạng 'module.path:callable_name'.")
    dependencies: list[str] = Field(
        default_factory=list,
        description="Danh sách gói Python phụ thuộc đã ghim phạm vi phiên bản.",
    )
    connector_definitions: list[ConnectorDefinitionSpec] = Field(
        min_length=1,
        description="Danh sách các đầu nối nguồn/đích do plugin cung cấp.",
    )
    supported_engines: list[str] = Field(
        min_length=1,
        description="Các execution engine được plugin hỗ trợ.",
    )
    required_capabilities: list[str] = Field(
        default_factory=list,
        description="Danh sách năng lực nền tảng/engine mà plugin yêu cầu.",
    )
    required_permissions: list[str] = Field(
        default_factory=list,
        description="Các quyền hệ thống tối thiểu cần cấp cho plugin khi chạy trong runtime.",
    )
    documentation: PluginDocumentation = Field(
        description="Tài liệu hướng dẫn Tiếng Việt của plugin."
    )
    compatibility: CompatibilitySpec = Field(
        default_factory=CompatibilitySpec,
        description="Ràng buộc tương thích phiên bản Python và `uip-core`.",
    )

    @field_validator("version", "api_version")
    @classmethod
    def _validate_semver_fields(cls, value: str) -> str:
        _parse_semver(value)
        return value

    @field_validator("entry_point")
    @classmethod
    def _validate_entry_point(cls, value: str) -> str:
        if _ENTRY_POINT_RE.fullmatch(value) is None:
            raise ValueError(
                f"Entry point '{value}' phải có định dạng 'module.path:callable_name'."
            )
        return value


def validate_manifest_compatibility(
    manifest: PluginManifest,
    core_api_version: str = _CORE_API_VERSION,
) -> None:
    """Kiểm tra tính tương thích `api_version` của `PluginManifest` với `uip-core`.

    Tham số:
        manifest: Bản khai báo plugin đã vượt qua xác thực Pydantic.
        core_api_version: Phiên bản hợp đồng hiện hành của `uip-core` (mặc định '1.0.0').

    Ngoại lệ:
        PluginValidationError: Phát sinh khi khác major version hoặc nằm ngoài khoảng
            `min_core_api_version` .. `max_core_api_version`.
    """
    core_tuple = _parse_semver(core_api_version)
    target_tuple = _parse_semver(manifest.api_version)
    min_tuple = _parse_semver(manifest.compatibility.min_core_api_version)
    max_tuple = (
        _parse_semver(manifest.compatibility.max_core_api_version)
        if manifest.compatibility.max_core_api_version is not None
        else None
    )

    if target_tuple[0] != core_tuple[0]:
        raise PluginValidationError(
            message=(
                f"Plugin '{manifest.plugin_id}' yêu cầu api_version '{manifest.api_version}' "
                f"không tương thích major version với lõi '{core_api_version}'."
            ),
            details={
                "plugin_id": manifest.plugin_id,
                "plugin_api_version": manifest.api_version,
                "core_api_version": core_api_version,
            },
        )

    if core_tuple < min_tuple or (max_tuple is not None and core_tuple > max_tuple):
        raise PluginValidationError(
            message=(
                f"Phiên bản lõi '{core_api_version}' nằm ngoài phạm vi tương thích của "
                f"plugin '{manifest.plugin_id}'."
            ),
            details={
                "plugin_id": manifest.plugin_id,
                "core_api_version": core_api_version,
                "min_core_api_version": manifest.compatibility.min_core_api_version,
                "max_core_api_version": manifest.compatibility.max_core_api_version,
            },
        )
