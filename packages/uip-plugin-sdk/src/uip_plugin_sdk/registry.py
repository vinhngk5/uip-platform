"""Khám phá Plugin qua Python entry points, quản lý vòng đời 8 trạng thái và Registry."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any

from pydantic import JsonValue
from uip_core import (
    Connection,
    ConnectionCheckResult,
    ConnectorDefinition,
    ConnectorDirection,
    ConnectorInstance,
    IntegrityVerificationError,
    Plugin,
    PluginNotApprovedError,
    PluginState,
    PluginValidationError,
    PluginVersion,
    SinkConnector,
    SourceConnector,
    is_plugin_executable,
    validate_manifest_compatibility,
)

from uip_plugin_sdk.base import PluginPackage

PLUGIN_ENTRY_POINT_GROUP = "uip.plugins"
EntryPointsDiscover = Callable[[str], Iterable[EntryPoint]]


def compute_file_sha256(artifact_path: str | Path) -> str:
    """Tính mã băm SHA-256 của tệp artifact (`.whl`) theo từng khối dữ liệu.

    Tham số:
        artifact_path: Đường dẫn tới tệp artifact trên hệ thống tệp.

    Giá trị trả về:
        Chuỗi SHA-256 thập lục phân chữ thường (64 ký tự).

    Ngoại lệ:
        IntegrityVerificationError: Khi tệp artifact không tồn tại hoặc không đọc được.
    """
    path = Path(artifact_path)
    if not path.is_file():
        raise IntegrityVerificationError(
            message=f"Không tìm thấy tệp artifact tại '{path}' để tính mã băm SHA-256.",
            details={"artifact_path": str(path)},
        )
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_artifact_sha256(artifact_path: str | Path, expected_sha256: str) -> str:
    """Đối chiếu mã băm SHA-256 thực tế của artifact với giá trị kỳ vọng.

    Ngoại lệ:
        IntegrityVerificationError: Khi mã băm không khớp hoặc chuỗi kỳ vọng rỗng.
    """
    normalized_expected = expected_sha256.strip().lower()
    if len(normalized_expected) != 64:
        raise IntegrityVerificationError(
            message="Mã băm SHA-256 kỳ vọng phải có đủ 64 ký tự thập lục phân.",
            details={"expected_sha256": expected_sha256},
        )
    actual = compute_file_sha256(artifact_path)
    if actual != normalized_expected:
        raise IntegrityVerificationError(
            message=(f"Mã băm SHA-256 của artifact '{artifact_path}' không khớp với bản đăng ký."),
            details={"expected_sha256": normalized_expected, "actual_sha256": actual},
        )
    return actual


class PluginDiscovery:
    """Bộ khám phá các gói Plugin UIP thông qua Python entry points (`uip.plugins`)."""

    def __init__(
        self,
        *,
        group: str = PLUGIN_ENTRY_POINT_GROUP,
        discover_fn: EntryPointsDiscover | None = None,
    ) -> None:
        self._group = group
        self._discover_fn = discover_fn

    def discover_packages(
        self,
        *,
        allow_names: set[str] | None = None,
    ) -> list[PluginPackage]:
        """Khám phá và nạp các `PluginPackage` từ entry points đã khai báo.

        Tham số:
            allow_names: Nếu truyền vào, chỉ nạp các entry point nằm trong danh sách tên này.

        Giá trị trả về:
            Danh sách `PluginPackage` đã được kiểm tra kiểu trả về.

        Ngoại lệ:
            PluginValidationError: Khi entry point không callable hoặc không trả về `PluginPackage`.
        """
        raw_eps = (
            self._discover_fn(self._group)
            if self._discover_fn is not None
            else entry_points(group=self._group)
        )
        packages: list[PluginPackage] = []
        for ep in sorted(raw_eps, key=lambda item: item.name):
            if allow_names is not None and ep.name not in allow_names:
                continue
            factory = ep.load()
            if not callable(factory):
                raise PluginValidationError(
                    message=f"Entry point '{ep.name}' phải trỏ tới một hàm có thể gọi.",
                    details={"entry_point": ep.name},
                )
            pkg = factory()
            if not isinstance(pkg, PluginPackage):
                raise PluginValidationError(
                    message=f"Entry point '{ep.name}' phải trả về đối tượng PluginPackage hợp lệ.",
                    details={"entry_point": ep.name},
                )
            packages.append(pkg)
        return packages


class PluginRegistry:
    """Bộ quản lý đăng ký Plugin, vòng đời 8 trạng thái, Connector & Connection.

    Mục đích:
        Quản lý tách bạch metadata của `Plugin`, `PluginVersion` (vòng đời 8 bước),
        `ConnectorDefinition` (từ manifest), `Connection` (tái sử dụng cấp Workspace)
        và `ConnectorInstance` (dùng trong Pipeline), đồng thời chặn mọi thực thi
        khi plugin chưa ở trạng thái `PluginState.ENABLED`.
    """

    def __init__(self, *, core_api_version: str = "1.0.0") -> None:
        self._core_api_version = core_api_version
        self._plugins: dict[str, Plugin] = {}
        self._versions: dict[tuple[str, str], PluginVersion] = {}
        self._packages: dict[tuple[str, str], PluginPackage] = {}
        self._definitions: dict[str, ConnectorDefinition] = {}
        self._definition_to_version: dict[str, tuple[str, str]] = {}
        self._connections: dict[str, Connection] = {}
        self._instances: dict[str, ConnectorInstance] = {}

    def register_package(
        self,
        package: PluginPackage,
        *,
        artifact_uri: str,
        artifact_sha256: str,
    ) -> PluginVersion:
        """Đăng ký một `PluginPackage` mới ở trạng thái `DISCOVERED`.

        Ngoại lệ:
            PluginValidationError: Khi phiên bản này đã được đăng ký trước đó.
        """
        manifest = package.manifest
        key = (manifest.plugin_id, manifest.version)
        if key in self._versions:
            raise PluginValidationError(
                message=(
                    f"Phiên bản '{manifest.version}' của plugin '{manifest.plugin_id}' "
                    "đã tồn tại trong Registry."
                ),
                details={"plugin_id": manifest.plugin_id, "version": manifest.version},
            )

        if manifest.plugin_id not in self._plugins:
            self._plugins[manifest.plugin_id] = Plugin(
                plugin_id=manifest.plugin_id,
                name=manifest.name,
                author=manifest.author,
                description=manifest.description,
            )

        plugin_version = PluginVersion(
            plugin_id=manifest.plugin_id,
            version=manifest.version,
            manifest=manifest,
            artifact_uri=artifact_uri,
            artifact_sha256=artifact_sha256,
            state=PluginState.DISCOVERED,
        )
        self._versions[key] = plugin_version
        self._packages[key] = package
        return plugin_version

    def get_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Lấy thông tin `PluginVersion` theo cặp `(plugin_id, version)`."""
        key = (plugin_id, version)
        if key not in self._versions:
            raise PluginValidationError(
                message=f"Không tìm thấy plugin '{plugin_id}' phiên bản '{version}'.",
                details={"plugin_id": plugin_id, "version": version},
            )
        return self._versions[key]

    def validate_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Kiểm tra tương thích `api_version`, kiểm tra factories và chuyển sang `VALIDATED`."""
        pv = self.get_version(plugin_id, version)
        pkg = self._packages[(plugin_id, version)]

        validate_manifest_compatibility(pv.manifest, core_api_version=self._core_api_version)
        missing = pkg.missing_connector_factories()
        if missing:
            raise PluginValidationError(
                message=(
                    f"Plugin '{plugin_id}' khai báo đầu nối trong manifest nhưng thiếu "
                    f"factory khởi tạo: {', '.join(missing)}."
                ),
                details={"plugin_id": plugin_id, "missing_connectors": missing},
            )

        updated = pv.transition_to(PluginState.VALIDATED)
        self._versions[(plugin_id, version)] = updated
        return updated

    def approve_version(
        self,
        plugin_id: str,
        version: str,
        *,
        actor_id: str,
        expected_sha256: str | None = None,
    ) -> PluginVersion:
        """Phê duyệt phiên bản Plugin (`VALIDATED -> APPROVED`) kèm đối chiếu SHA-256 nếu có."""
        pv = self.get_version(plugin_id, version)
        if expected_sha256 is not None and pv.artifact_sha256 != expected_sha256.strip().lower():
            raise IntegrityVerificationError(
                message=f"Mã băm SHA-256 của plugin '{plugin_id}@{version}' không khớp.",
                details={
                    "expected_sha256": expected_sha256,
                    "actual_sha256": pv.artifact_sha256,
                },
            )
        updated = pv.transition_to(PluginState.APPROVED, actor_id=actor_id)
        self._versions[(plugin_id, version)] = updated
        return updated

    def install_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Cài đặt phiên bản Plugin (`APPROVED -> INSTALLED`) vào danh sách runtime cho phép."""
        pv = self.get_version(plugin_id, version)
        updated = pv.transition_to(PluginState.INSTALLED)
        self._versions[(plugin_id, version)] = updated

        for spec in updated.manifest.connector_definitions:
            definition = ConnectorDefinition(
                plugin_version_id=updated.id,
                connector_id=spec.connector_id,
                name=spec.name,
                version=spec.version,
                direction=spec.direction,
                capabilities=set(spec.capabilities),
                configuration_schema=spec.configuration_schema,
                authentication_types=spec.authentication_types,
                supported_engines=spec.supported_engines,
            )
            self._definitions[definition.id] = definition
            self._definition_to_version[definition.id] = (plugin_id, version)

        return updated

    def enable_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Kích hoạt phiên bản Plugin (`INSTALLED` hoặc `DISABLED` -> `ENABLED`)."""
        pv = self.get_version(plugin_id, version)
        updated = pv.transition_to(PluginState.ENABLED)
        self._versions[(plugin_id, version)] = updated
        return updated

    def disable_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Tạm vô hiệu hóa phiên bản Plugin (`ENABLED -> DISABLED`)."""
        pv = self.get_version(plugin_id, version)
        updated = pv.transition_to(PluginState.DISABLED)
        self._versions[(plugin_id, version)] = updated
        return updated

    def deprecate_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Đánh dấu lỗi thời phiên bản Plugin (`INSTALLED`/`ENABLED`/`DISABLED` -> `DEPRECATED`)."""
        pv = self.get_version(plugin_id, version)
        updated = pv.transition_to(PluginState.DEPRECATED)
        self._versions[(plugin_id, version)] = updated
        return updated

    def remove_version(self, plugin_id: str, version: str) -> PluginVersion:
        """Gỡ bỏ phiên bản Plugin sang trạng thái `REMOVED`."""
        pv = self.get_version(plugin_id, version)
        updated = pv.transition_to(PluginState.REMOVED)
        self._versions[(plugin_id, version)] = updated
        return updated

    def list_connector_definitions(
        self,
        *,
        enabled_only: bool = True,
    ) -> list[ConnectorDefinition]:
        """Liệt kê các `ConnectorDefinition` đã đăng ký (mặc định chỉ lấy của plugin `ENABLED`)."""
        result: list[ConnectorDefinition] = []
        for def_id, definition in self._definitions.items():
            pv_key = self._definition_to_version[def_id]
            pv = self._versions[pv_key]
            if enabled_only and not is_plugin_executable(pv.state):
                continue
            result.append(definition)
        return result

    def find_definition_by_connector_id(self, connector_id: str) -> ConnectorDefinition:
        """Tìm `ConnectorDefinition` theo `connector_id` của plugin đang khả dụng."""
        for definition in self.list_connector_definitions(enabled_only=False):
            if definition.connector_id == connector_id:
                return definition
        raise PluginValidationError(
            message=f"Không tìm thấy đặc tả đầu nối '{connector_id}' trong Registry.",
            details={"connector_id": connector_id},
        )

    def _require_executable_package(
        self, connector_definition_id: str
    ) -> tuple[ConnectorDefinition, PluginPackage]:
        """Kiểm tra `ConnectorDefinition` thuộc về `PluginVersion` đang ở trạng thái `ENABLED`."""
        if connector_definition_id not in self._definitions:
            raise PluginValidationError(
                message=f"Không tìm thấy ConnectorDefinition '{connector_definition_id}'.",
                details={"connector_definition_id": connector_definition_id},
            )
        definition = self._definitions[connector_definition_id]
        pv_key = self._definition_to_version[connector_definition_id]
        pv = self._versions[pv_key]
        if not is_plugin_executable(pv.state):
            raise PluginNotApprovedError(
                message=(
                    f"Plugin '{pv.plugin_id}@{pv.version}' đang ở trạng thái '{pv.state.value}', "
                    "chưa được kích hoạt (ENABLED) nên không thể thực thi đầu nối."
                ),
                details={
                    "plugin_id": pv.plugin_id,
                    "version": pv.version,
                    "current_state": pv.state.value,
                },
            )
        return definition, self._packages[pv_key]

    def instantiate_source(self, connector_definition_id: str) -> SourceConnector:
        """Khởi tạo `SourceConnector` sau khi xác nhận plugin đang ở trạng thái `ENABLED`."""
        definition, pkg = self._require_executable_package(connector_definition_id)
        if definition.direction != ConnectorDirection.SOURCE:
            raise PluginValidationError(
                message=f"Đầu nối '{definition.connector_id}' không phải đầu nối nguồn (SOURCE).",
                details={"connector_id": definition.connector_id},
            )
        return pkg.create_source(definition.connector_id)

    def instantiate_sink(self, connector_definition_id: str) -> SinkConnector:
        """Khởi tạo `SinkConnector` sau khi xác nhận plugin đang ở trạng thái `ENABLED`."""
        definition, pkg = self._require_executable_package(connector_definition_id)
        if definition.direction != ConnectorDirection.SINK:
            raise PluginValidationError(
                message=f"Đầu nối '{definition.connector_id}' không phải đầu nối đích (SINK).",
                details={"connector_id": definition.connector_id},
            )
        return pkg.create_sink(definition.connector_id)

    def register_connection(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        name: str,
        connector_definition_id: str,
        endpoint_config: dict[str, JsonValue] | None = None,
        secret_ref_ids: list[str] | None = None,
    ) -> Connection:
        """Tạo và lưu một `Connection` tái sử dụng trong Workspace (chỉ giữ `secret_ref_ids`)."""
        self._require_executable_package(connector_definition_id)
        connection = Connection(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            name=name,
            connector_definition_id=connector_definition_id,
            endpoint_config=endpoint_config or {},
            secret_ref_ids=secret_ref_ids or [],
        )
        self._connections[connection.id] = connection
        return connection

    def create_connector_instance(
        self,
        *,
        tenant_id: str,
        workspace_id: str,
        connector_definition_id: str,
        name: str,
        config: dict[str, JsonValue],
        connection_id: str | None = None,
    ) -> ConnectorInstance:
        """Tạo `ConnectorInstance` cho Pipeline và validate cấu hình bằng connector tương ứng."""
        definition, _ = self._require_executable_package(connector_definition_id)
        connector: SourceConnector | SinkConnector = (
            self.instantiate_source(connector_definition_id)
            if definition.direction == ConnectorDirection.SOURCE
            else self.instantiate_sink(connector_definition_id)
        )
        merged_config: dict[str, Any] = {}
        if connection_id is not None:
            if connection_id not in self._connections:
                raise PluginValidationError(
                    message=f"Không tìm thấy Connection '{connection_id}'.",
                    details={"connection_id": connection_id},
                )
            merged_config.update(self._connections[connection_id].endpoint_config)
        merged_config.update(config)

        validation = connector.validate_config(merged_config)
        if not validation.is_valid:
            raise PluginValidationError(
                message="Cấu hình ConnectorInstance không hợp lệ: " + "; ".join(validation.errors),
                details={"errors": validation.errors},
            )

        instance = ConnectorInstance(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            connector_definition_id=connector_definition_id,
            connection_id=connection_id,
            name=name,
            direction=definition.direction,
            config=config,
        )
        self._instances[instance.id] = instance
        return instance

    def check_connection_health(
        self,
        connection_id: str,
        *,
        secrets: dict[str, str] | None = None,
    ) -> ConnectionCheckResult:
        """Thực thi kiểm tra sức khỏe cho `Connection` thông qua connector tương ứng.

        Lưu ý:
            Trong kiến trúc sản xuất UIP, phương thức này được gọi bên trong Data Plane /
            Ephemeral Diagnostic Task (tuyệt đối không chạy trong tiến trình web Control Plane).
        """
        if connection_id not in self._connections:
            raise PluginValidationError(
                message=f"Không tìm thấy Connection '{connection_id}'.",
                details={"connection_id": connection_id},
            )
        conn = self._connections[connection_id]
        definition, _ = self._require_executable_package(conn.connector_definition_id)
        connector: SourceConnector | SinkConnector = (
            self.instantiate_source(conn.connector_definition_id)
            if definition.direction == ConnectorDirection.SOURCE
            else self.instantiate_sink(conn.connector_definition_id)
        )
        result = connector.verify_connection(dict(conn.endpoint_config), secrets=secrets)
        updated = conn.model_copy(
            update={
                "last_verified_at": datetime.now(UTC),
                "last_health_status": "HEALTHY" if result.ok else "UNHEALTHY",
                "updated_at": datetime.now(UTC),
            }
        )
        self._connections[connection_id] = updated
        return result
