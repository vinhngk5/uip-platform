"""Tầng dịch vụ ứng dụng (Application Services) cho 12 module của Control Plane."""

from __future__ import annotations

import ipaddress
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uip_core import (
    AuditResult,
    ConnectorConfigError,
    ConnectorDirection,
    ExecutionEngine,
    JobState,
    PipelineState,
    PluginManifest,
    PluginState,
    Runtime,
    TenantAccessDeniedError,
    ValidationError,
    validate_job_transition,
    validate_manifest_compatibility,
    validate_pipeline_transition,
    validate_plugin_transition,
)

from uip_control_plane.application.errors import ConflictError, ResourceNotFoundError
from uip_control_plane.domain.models import AuthPrincipal
from uip_control_plane.domain.rbac import resolve_permissions
from uip_control_plane.infrastructure.auth import generate_api_key, hash_api_key
from uip_control_plane.infrastructure.database import set_tenant_rls_context
from uip_control_plane.infrastructure.orm_models import (
    ApiKeyORM,
    AuditEventORM,
    ConnectionORM,
    ConnectorDefinitionORM,
    ConnectorInstanceORM,
    DiagnosticTaskORM,
    ExecutionAttemptORM,
    ExecutionEngineORM,
    ExecutionJobORM,
    PipelineDefinitionORM,
    PluginORM,
    PluginVersionORM,
    RoleORM,
    RuntimeORM,
    SecretReferenceORM,
    TenantORM,
    UserORM,
    WorkerORM,
    WorkspaceORM,
)
from uip_control_plane.infrastructure.outbox import append_outbox_event
from uip_control_plane.infrastructure.repositories import paginate_query

_SSRF_INTERNAL_SUFFIXES = (".localhost", ".local", ".internal")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _check_endpoint_ssrf_safe(endpoint_config: dict[str, Any]) -> None:
    """Kiểm tra sơ bộ URL trong `endpoint_config` chống SSRF ngay ở Control Plane."""
    for key in ("url", "base_url", "endpoint_url"):
        raw_val = endpoint_config.get(key)
        if not isinstance(raw_val, str) or not raw_val.strip():
            continue
        parsed = urlsplit(raw_val.strip())
        if parsed.scheme.lower() not in ("http", "https"):
            raise ConnectorConfigError(
                message=f"URL '{raw_val}' phải dùng giao thức HTTP hoặc HTTPS.",
                error_code="SSRF_URL_BLOCKED",
            )
        host = (parsed.hostname or "").strip().rstrip(".").lower()
        if not host or host == "localhost" or host.endswith(_SSRF_INTERNAL_SUFFIXES):
            raise ConnectorConfigError(
                message=f"URL '{raw_val}' trỏ tới địa chỉ nội bộ đã bị chặn chống SSRF.",
                error_code="SSRF_URL_BLOCKED",
            )
        try:
            ip = ipaddress.ip_address(host.strip("[]"))
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
                raise ConnectorConfigError(
                    message=f"URL '{raw_val}' trỏ tới IP nội bộ/loopback đã bị chặn chống SSRF.",
                    error_code="SSRF_URL_BLOCKED",
                )
        except ValueError:
            pass


def resolve_effective_tenant(
    principal: AuthPrincipal,
    requested_tenant_id: str | None = None,
) -> str:
    """Xác định `tenant_id` hiệu lực và chặn truy cập chéo Tenant."""
    if principal.is_platform_admin:
        effective = requested_tenant_id or principal.tenant_id
        if not effective:
            raise ValidationError(
                message="Cần cung cấp mã Tenant (tenant_id) để thực hiện thao tác này.",
                error_code="TENANT_ID_REQUIRED",
            )
        return effective

    if not principal.tenant_id:
        raise TenantAccessDeniedError(
            message="Tài khoản không được gắn với bất kỳ Tenant hợp lệ nào."
        )
    if requested_tenant_id is not None and requested_tenant_id != principal.tenant_id:
        raise TenantAccessDeniedError(
            message="Không được phép truy cập hoặc thao tác trên tài nguyên của Tenant khác.",
            details={"requested_tenant_id": requested_tenant_id},
        )
    return principal.tenant_id


class ControlPlaneService:
    """Tập trung điều phối nghiệp vụ cho 12 module của Control Plane trên giao dịch Async."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _record_audit(
        self,
        *,
        tenant_id: str | None,
        actor_id: str,
        resource: str,
        resource_id: str | None,
        action: str,
        result: AuditResult = AuditResult.SUCCESS,
        details: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> None:
        self._session.add(
            AuditEventORM(
                id=_new_id("aud"),
                tenant_id=tenant_id,
                actor_id=actor_id,
                resource=resource,
                resource_id=resource_id,
                action=action,
                result=result.value,
                trace_id=trace_id,
                details_json=details or {},
                occurred_at=_utc_now(),
            )
        )

    async def _get_tenant_scoped(
        self,
        model_cls: Any,
        *,
        entity_id: str,
        tenant_id: str,
        resource_label: str,
    ) -> Any:
        await set_tenant_rls_context(self._session, tenant_id)
        stmt = select(model_cls).where(model_cls.id == entity_id, model_cls.tenant_id == tenant_id)
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise ResourceNotFoundError(
                message=f"Không tìm thấy {resource_label} '{entity_id}' trong Tenant hiện tại.",
                details={"resource": resource_label, "id": entity_id},
            )
        return row

    # ------------------------------------------------------------------
    # Identity & API Keys
    # ------------------------------------------------------------------
    async def authenticate_api_key(self, raw_key: str) -> AuthPrincipal | None:
        """Xác thực API Key băm SHA-256 và trả về `AuthPrincipal` hiệu lực."""
        key_hash = hash_api_key(raw_key)
        row = (
            await self._session.execute(
                select(ApiKeyORM).where(
                    ApiKeyORM.key_hash == key_hash,
                    ApiKeyORM.is_revoked.is_(False),
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        custom_perms = await self.get_custom_role_permissions(row.tenant_id)
        perms = frozenset(resolve_permissions(row.roles_json, custom_perms))
        return AuthPrincipal(
            subject=row.subject,
            tenant_id=row.tenant_id,
            roles=tuple(row.roles_json),
            permissions=perms,
            auth_method="api_key",
            is_service_account=True,
        )

    async def get_custom_role_permissions(self, tenant_id: str | None) -> dict[str, set[str]]:
        """Tải các vai trò RBAC tùy chỉnh từ bảng `roles`."""
        stmt = select(RoleORM)
        if tenant_id is not None:
            stmt = stmt.where((RoleORM.tenant_id == tenant_id) | (RoleORM.tenant_id.is_(None)))
        rows = (await self._session.execute(stmt)).scalars().all()
        return {row.name: set(row.permissions_json) for row in rows}

    async def create_api_key(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        name: str,
        roles: list[str],
    ) -> tuple[ApiKeyORM, str]:
        """Tạo API Key mới và trả về `(record, raw_key_một_lần)`."""
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await set_tenant_rls_context(self._session, eff_tenant)
        raw_key, prefix, key_hash = generate_api_key()
        row = ApiKeyORM(
            id=_new_id("key"),
            tenant_id=eff_tenant,
            subject=principal.subject,
            name=name,
            key_prefix=prefix,
            key_hash=key_hash,
            roles_json=roles or list(principal.roles),
            is_revoked=False,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="api_key",
            resource_id=row.id,
            action="api_key:create",
        )
        await self._session.commit()
        return row, raw_key

    async def rotate_api_key(
        self, *, principal: AuthPrincipal, key_id: str
    ) -> tuple[ApiKeyORM, str]:
        """Thu hồi API Key cũ và phát hành khóa thay thế mới."""
        eff_tenant = resolve_effective_tenant(principal)
        old_key: ApiKeyORM = await self._get_tenant_scoped(
            ApiKeyORM, entity_id=key_id, tenant_id=eff_tenant, resource_label="API Key"
        )
        old_key.is_revoked = True
        old_key.revoked_at = _utc_now()
        raw_key, prefix, key_hash = generate_api_key()
        new_row = ApiKeyORM(
            id=_new_id("key"),
            tenant_id=eff_tenant,
            subject=old_key.subject,
            name=old_key.name,
            key_prefix=prefix,
            key_hash=key_hash,
            roles_json=list(old_key.roles_json),
            is_revoked=False,
        )
        self._session.add(new_row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="api_key",
            resource_id=new_row.id,
            action="api_key:rotate",
            details={"replaced_key_id": key_id},
        )
        await self._session.commit()
        return new_row, raw_key

    async def revoke_api_key(self, *, principal: AuthPrincipal, key_id: str) -> ApiKeyORM:
        """Thu hồi vĩnh viễn một API Key."""
        eff_tenant = resolve_effective_tenant(principal)
        row: ApiKeyORM = await self._get_tenant_scoped(
            ApiKeyORM, entity_id=key_id, tenant_id=eff_tenant, resource_label="API Key"
        )
        row.is_revoked = True
        row.revoked_at = _utc_now()
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="api_key",
            resource_id=row.id,
            action="api_key:revoke",
        )
        await self._session.commit()
        return row

    async def create_user(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        email: str,
        display_name: str,
        roles: list[str],
        is_service_account: bool = False,
    ) -> UserORM:
        """Tạo người dùng hoặc Service Identity thuộc Tenant."""
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        existing = (
            await self._session.execute(select(UserORM).where(UserORM.email == email))
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(message=f"Email '{email}' đã tồn tại trong hệ thống.")
        row = UserORM(
            id=_new_id("usr"),
            tenant_id=eff_tenant,
            email=email,
            display_name=display_name,
            is_service_account=is_service_account,
            roles_json=roles,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="user",
            resource_id=row.id,
            action="user:create",
        )
        await self._session.commit()
        return row

    # ------------------------------------------------------------------
    # Tenants & Workspaces
    # ------------------------------------------------------------------
    async def create_tenant(
        self,
        *,
        principal: AuthPrincipal,
        slug: str,
        name: str,
        max_concurrent_jobs: int = 10,
    ) -> TenantORM:
        """Tạo một Tenant mới (chỉ Platform Admin)."""
        existing = (
            await self._session.execute(select(TenantORM).where(TenantORM.slug == slug))
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(message=f"Slug Tenant '{slug}' đã tồn tại.")
        row = TenantORM(
            id=_new_id("tnt"),
            slug=slug,
            name=name,
            max_concurrent_jobs=max_concurrent_jobs,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=row.id,
            actor_id=principal.subject,
            resource="tenant",
            resource_id=row.id,
            action="tenant:create",
        )
        await self._session.commit()
        return row

    async def list_tenants(
        self, *, principal: AuthPrincipal, page: int, page_size: int
    ) -> tuple[list[TenantORM], int]:
        """Liệt kê Tenant: Platform Admin thấy tất cả, người dùng thường chỉ thấy Tenant mình."""
        extra = () if principal.is_platform_admin else (TenantORM.id == principal.tenant_id,)
        return await paginate_query(
            self._session,
            model_cls=TenantORM,
            page=page,
            page_size=page_size,
            extra_filters=extra,
        )

    async def get_tenant(self, *, principal: AuthPrincipal, tenant_id: str) -> TenantORM:
        """Lấy chi tiết Tenant có kiểm tra ranh giới sở hữu."""
        if not principal.is_platform_admin and principal.tenant_id != tenant_id:
            raise TenantAccessDeniedError(message="Không có quyền xem thông tin của Tenant khác.")
        row = (
            await self._session.execute(select(TenantORM).where(TenantORM.id == tenant_id))
        ).scalar_one_or_none()
        if row is None:
            raise ResourceNotFoundError(message=f"Không tìm thấy Tenant '{tenant_id}'.")
        return row

    async def create_workspace(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        slug: str,
        name: str,
        description: str = "",
    ) -> WorkspaceORM:
        """Tạo Workspace thuộc Tenant hiệu lực."""
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await set_tenant_rls_context(self._session, eff_tenant)
        row = WorkspaceORM(
            id=_new_id("wsp"),
            tenant_id=eff_tenant,
            slug=slug,
            name=name,
            description=description,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="workspace",
            resource_id=row.id,
            action="workspace:create",
        )
        await self._session.commit()
        return row

    async def list_workspaces(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[WorkspaceORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=WorkspaceORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    # ------------------------------------------------------------------
    # Plugins & ConnectorDefinitions
    # ------------------------------------------------------------------
    async def register_plugin(
        self,
        *,
        principal: AuthPrincipal,
        manifest_data: dict[str, Any],
        artifact_uri: str,
        artifact_sha256: str,
    ) -> PluginVersionORM:
        """Đăng ký `PluginManifest` mới ở trạng thái `DISCOVERED` (không thực thi mã)."""
        manifest = PluginManifest.model_validate(manifest_data)
        dup = (
            await self._session.execute(
                select(PluginVersionORM).where(
                    PluginVersionORM.plugin_id == manifest.plugin_id,
                    PluginVersionORM.version == manifest.version,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError(
                message=f"Plugin '{manifest.plugin_id}' phiên bản '{manifest.version}' đã tồn tại."
            )

        plugin_row = (
            await self._session.execute(
                select(PluginORM).where(PluginORM.plugin_id == manifest.plugin_id)
            )
        ).scalar_one_or_none()
        if plugin_row is None:
            self._session.add(
                PluginORM(
                    id=_new_id("plg"),
                    plugin_id=manifest.plugin_id,
                    name=manifest.name,
                    author=manifest.author,
                    description=manifest.description,
                )
            )

        pv = PluginVersionORM(
            id=_new_id("plv"),
            plugin_id=manifest.plugin_id,
            version=manifest.version,
            manifest_json=manifest.model_dump(mode="json"),
            artifact_uri=artifact_uri,
            artifact_sha256=artifact_sha256.lower(),
            state=PluginState.DISCOVERED.value,
        )
        self._session.add(pv)
        await self._record_audit(
            tenant_id=None,
            actor_id=principal.subject,
            resource="plugin_version",
            resource_id=pv.id,
            action="plugin:register",
            details={"plugin_id": manifest.plugin_id, "version": manifest.version},
        )
        await self._session.commit()
        return pv

    async def transition_plugin(
        self,
        *,
        principal: AuthPrincipal,
        plugin_id: str,
        version: str,
        target_state: PluginState,
    ) -> PluginVersionORM:
        """Chuyển trạng thái `PluginVersion` theo đúng máy trạng thái 8 bước của `uip-core`."""
        pv = (
            await self._session.execute(
                select(PluginVersionORM).where(
                    PluginVersionORM.plugin_id == plugin_id,
                    PluginVersionORM.version == version,
                )
            )
        ).scalar_one_or_none()
        if pv is None:
            raise ResourceNotFoundError(
                message=f"Không tìm thấy plugin '{plugin_id}' phiên bản '{version}'."
            )

        current = PluginState(pv.state)
        validated = validate_plugin_transition(current, target_state)

        if validated == PluginState.VALIDATED:
            manifest = PluginManifest.model_validate(pv.manifest_json)
            validate_manifest_compatibility(manifest)
        elif validated == PluginState.APPROVED:
            pv.approved_by = principal.subject
            pv.approved_at = _utc_now()
        elif validated == PluginState.INSTALLED:
            manifest = PluginManifest.model_validate(pv.manifest_json)
            for spec in manifest.connector_definitions:
                self._session.add(
                    ConnectorDefinitionORM(
                        id=_new_id("cdf"),
                        plugin_version_id=pv.id,
                        connector_id=spec.connector_id,
                        name=spec.name,
                        version=spec.version,
                        direction=spec.direction.value,
                        capabilities_json=[cap.value for cap in spec.capabilities],
                        configuration_schema_json=spec.configuration_schema,
                        authentication_types_json=spec.authentication_types,
                        supported_engines_json=spec.supported_engines,
                    )
                )

        pv.state = validated.value
        await self._record_audit(
            tenant_id=None,
            actor_id=principal.subject,
            resource="plugin_version",
            resource_id=pv.id,
            action=f"plugin:{validated.value.lower()}",
            details={"plugin_id": plugin_id, "version": version},
        )
        await self._session.commit()
        return pv

    async def list_plugins(
        self, *, page: int, page_size: int
    ) -> tuple[list[PluginVersionORM], int]:
        return await paginate_query(
            self._session,
            model_cls=PluginVersionORM,
            page=page,
            page_size=page_size,
        )

    async def list_connector_definitions(
        self, *, page: int, page_size: int
    ) -> tuple[list[ConnectorDefinitionORM], int]:
        return await paginate_query(
            self._session,
            model_cls=ConnectorDefinitionORM,
            page=page,
            page_size=page_size,
            sort_by="connector_id",
            sort_order="asc",
        )

    # ------------------------------------------------------------------
    # Secrets, Connections, ConnectorInstances & Ephemeral Diagnostics
    # ------------------------------------------------------------------
    async def create_secret_reference(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        provider: str,
        secret_key: str,
        version: str = "latest",
    ) -> SecretReferenceORM:
        """Lưu metadata `SecretReference` (không bao giờ lưu hoặc nhận giá trị secret thô)."""
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await set_tenant_rls_context(self._session, eff_tenant)
        row = SecretReferenceORM(
            id=_new_id("sec"),
            tenant_id=eff_tenant,
            provider=provider,
            secret_key=secret_key,
            version=version,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="secret_reference",
            resource_id=row.id,
            action="secret:create",
        )
        await self._session.commit()
        return row

    async def list_secret_references(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[SecretReferenceORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=SecretReferenceORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    async def create_connection(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        workspace_id: str,
        name: str,
        connector_definition_id: str,
        endpoint_config: dict[str, Any],
        secret_ref_ids: list[str],
    ) -> ConnectionORM:
        """Tạo `Connection` cấp Workspace, kiểm tra SSRF sơ bộ và gắn `SecretReference`."""
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await self._get_tenant_scoped(
            WorkspaceORM, entity_id=workspace_id, tenant_id=eff_tenant, resource_label="Workspace"
        )
        _check_endpoint_ssrf_safe(endpoint_config)
        row = ConnectionORM(
            id=_new_id("cnn"),
            tenant_id=eff_tenant,
            workspace_id=workspace_id,
            name=name,
            connector_definition_id=connector_definition_id,
            endpoint_config_json=endpoint_config,
            secret_ref_ids_json=secret_ref_ids,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="connection",
            resource_id=row.id,
            action="connection:create",
        )
        await self._session.commit()
        return row

    async def list_connections(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ConnectionORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=ConnectionORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    async def get_connection(
        self, *, principal: AuthPrincipal, connection_id: str
    ) -> ConnectionORM:
        eff_tenant = resolve_effective_tenant(principal)
        row: ConnectionORM = await self._get_tenant_scoped(
            ConnectionORM,
            entity_id=connection_id,
            tenant_id=eff_tenant,
            resource_label="Connection",
        )
        return row

    async def delete_connection(self, *, principal: AuthPrincipal, connection_id: str) -> None:
        eff_tenant = resolve_effective_tenant(principal)
        row = await self._get_tenant_scoped(
            ConnectionORM,
            entity_id=connection_id,
            tenant_id=eff_tenant,
            resource_label="Connection",
        )
        await self._session.delete(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="connection",
            resource_id=connection_id,
            action="connection:delete",
        )
        await self._session.commit()

    async def request_connection_verification(
        self,
        *,
        principal: AuthPrincipal,
        connection_id: str,
    ) -> DiagnosticTaskORM:
        """Phát hành *Ephemeral Diagnostic Task* sang Outbox (không chạy plugin trực tiếp)."""
        eff_tenant = resolve_effective_tenant(principal)
        conn: ConnectionORM = await self._get_tenant_scoped(
            ConnectionORM,
            entity_id=connection_id,
            tenant_id=eff_tenant,
            resource_label="Connection",
        )
        _check_endpoint_ssrf_safe(conn.endpoint_config_json)

        task = DiagnosticTaskORM(
            id=_new_id("dgn"),
            tenant_id=eff_tenant,
            workspace_id=conn.workspace_id,
            connection_id=conn.id,
            task_type="verify_connection",
            status="PENDING",
        )
        self._session.add(task)
        await append_outbox_event(
            self._session,
            tenant_id=eff_tenant,
            aggregate_type="diagnostic_task",
            aggregate_id=task.id,
            event_type="connection.verify_requested",
            payload={
                "diagnostic_task_id": task.id,
                "tenant_id": eff_tenant,
                "workspace_id": conn.workspace_id,
                "connection_id": conn.id,
                "connector_definition_id": conn.connector_definition_id,
            },
        )
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="connection",
            resource_id=conn.id,
            action="connection:verify_requested",
            details={"diagnostic_task_id": task.id},
        )
        await self._session.commit()
        return task

    async def get_diagnostic_task(
        self, *, principal: AuthPrincipal, task_id: str
    ) -> DiagnosticTaskORM:
        eff_tenant = resolve_effective_tenant(principal)
        row: DiagnosticTaskORM = await self._get_tenant_scoped(
            DiagnosticTaskORM,
            entity_id=task_id,
            tenant_id=eff_tenant,
            resource_label="DiagnosticTask",
        )
        return row

    async def create_connector_instance(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        workspace_id: str,
        connector_definition_id: str,
        connection_id: str | None,
        name: str,
        direction: ConnectorDirection,
        config: dict[str, Any],
    ) -> ConnectorInstanceORM:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await self._get_tenant_scoped(
            WorkspaceORM, entity_id=workspace_id, tenant_id=eff_tenant, resource_label="Workspace"
        )
        if connection_id is not None:
            await self._get_tenant_scoped(
                ConnectionORM,
                entity_id=connection_id,
                tenant_id=eff_tenant,
                resource_label="Connection",
            )
        row = ConnectorInstanceORM(
            id=_new_id("cin"),
            tenant_id=eff_tenant,
            workspace_id=workspace_id,
            connector_definition_id=connector_definition_id,
            connection_id=connection_id,
            name=name,
            direction=direction.value,
            config_json=config,
        )
        self._session.add(row)
        await self._session.commit()
        return row

    async def list_connector_instances(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ConnectorInstanceORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=ConnectorInstanceORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    # ------------------------------------------------------------------
    # Pipelines, Engines, Runtimes, Jobs & Workers
    # ------------------------------------------------------------------
    async def create_pipeline(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        workspace_id: str,
        name: str,
        target_engine: str,
        definition_payload: dict[str, Any],
        schedule_cron: str | None = None,
    ) -> PipelineDefinitionORM:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        await self._get_tenant_scoped(
            WorkspaceORM, entity_id=workspace_id, tenant_id=eff_tenant, resource_label="Workspace"
        )
        row = PipelineDefinitionORM(
            id=_new_id("pip"),
            tenant_id=eff_tenant,
            workspace_id=workspace_id,
            name=name,
            version=1,
            state=PipelineState.DRAFT.value,
            target_engine=target_engine,
            definition_json=definition_payload,
            schedule_cron=schedule_cron,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="pipeline",
            resource_id=row.id,
            action="pipeline:create",
        )
        await self._session.commit()
        return row

    async def list_pipelines(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[PipelineDefinitionORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=PipelineDefinitionORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    async def get_pipeline(
        self, *, principal: AuthPrincipal, pipeline_id: str
    ) -> PipelineDefinitionORM:
        eff_tenant = resolve_effective_tenant(principal)
        row: PipelineDefinitionORM = await self._get_tenant_scoped(
            PipelineDefinitionORM,
            entity_id=pipeline_id,
            tenant_id=eff_tenant,
            resource_label="Pipeline",
        )
        return row

    async def transition_pipeline(
        self,
        *,
        principal: AuthPrincipal,
        pipeline_id: str,
        target_state: PipelineState,
    ) -> PipelineDefinitionORM:
        eff_tenant = resolve_effective_tenant(principal)
        row: PipelineDefinitionORM = await self._get_tenant_scoped(
            PipelineDefinitionORM,
            entity_id=pipeline_id,
            tenant_id=eff_tenant,
            resource_label="Pipeline",
        )
        validated = validate_pipeline_transition(PipelineState(row.state), target_state)
        row.state = validated.value
        row.updated_at = _utc_now()
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="pipeline",
            resource_id=row.id,
            action=f"pipeline:{validated.value.lower()}",
        )
        await self._session.commit()
        return row

    async def submit_job(
        self,
        *,
        principal: AuthPrincipal,
        pipeline_id: str,
        idempotency_key: str,
        trace_id: str | None = None,
    ) -> tuple[ExecutionJobORM, bool]:
        """Tạo `ExecutionJob` gắn cứng `pipeline_version` + `OutboxEvent` trong một giao dịch."""
        eff_tenant = resolve_effective_tenant(principal)
        pipe: PipelineDefinitionORM = await self._get_tenant_scoped(
            PipelineDefinitionORM,
            entity_id=pipeline_id,
            tenant_id=eff_tenant,
            resource_label="Pipeline",
        )
        if pipe.state != PipelineState.ACTIVE.value:
            raise ConflictError(
                message=(
                    f"Pipeline '{pipe.name}' đang ở trạng thái '{pipe.state}'. "
                    "Chỉ Pipeline ở trạng thái ACTIVE mới được phép khởi chạy Job."
                ),
                error_code="PIPELINE_NOT_ACTIVE",
            )

        existing = (
            await self._session.execute(
                select(ExecutionJobORM).where(
                    ExecutionJobORM.tenant_id == eff_tenant,
                    ExecutionJobORM.pipeline_id == pipe.id,
                    ExecutionJobORM.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

        job = ExecutionJobORM(
            id=_new_id("job"),
            tenant_id=eff_tenant,
            workspace_id=pipe.workspace_id,
            pipeline_id=pipe.id,
            pipeline_version=pipe.version,
            engine_type=pipe.target_engine,
            idempotency_key=idempotency_key,
            state=JobState.CREATED.value,
            trace_id=trace_id,
        )
        self._session.add(job)
        await append_outbox_event(
            self._session,
            tenant_id=eff_tenant,
            aggregate_type="execution_job",
            aggregate_id=job.id,
            event_type="job.execution_requested",
            payload={
                "job_id": job.id,
                "tenant_id": eff_tenant,
                "workspace_id": pipe.workspace_id,
                "pipeline_id": pipe.id,
                "pipeline_version": pipe.version,
                "engine_type": pipe.target_engine,
                "idempotency_key": idempotency_key,
            },
            trace_id=trace_id,
        )
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="execution_job",
            resource_id=job.id,
            action="job:submit",
            details={"pipeline_id": pipe.id, "pipeline_version": pipe.version},
            trace_id=trace_id,
        )
        await self._session.commit()
        return job, True

    async def list_jobs(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ExecutionJobORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=ExecutionJobORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
        )

    async def get_job(self, *, principal: AuthPrincipal, job_id: str) -> ExecutionJobORM:
        eff_tenant = resolve_effective_tenant(principal)
        row: ExecutionJobORM = await self._get_tenant_scoped(
            ExecutionJobORM, entity_id=job_id, tenant_id=eff_tenant, resource_label="ExecutionJob"
        )
        return row

    async def cancel_job(self, *, principal: AuthPrincipal, job_id: str) -> ExecutionJobORM:
        eff_tenant = resolve_effective_tenant(principal)
        job: ExecutionJobORM = await self._get_tenant_scoped(
            ExecutionJobORM, entity_id=job_id, tenant_id=eff_tenant, resource_label="ExecutionJob"
        )
        validated = validate_job_transition(JobState(job.state), JobState.CANCELLED)
        job.state = validated.value
        job.finished_at = _utc_now()
        await append_outbox_event(
            self._session,
            tenant_id=eff_tenant,
            aggregate_type="execution_job",
            aggregate_id=job.id,
            event_type="job.cancel_requested",
            payload={"job_id": job.id, "tenant_id": eff_tenant},
        )
        await self._record_audit(
            tenant_id=eff_tenant,
            actor_id=principal.subject,
            resource="execution_job",
            resource_id=job.id,
            action="job:cancel",
        )
        await self._session.commit()
        return job

    async def list_job_attempts(
        self, *, principal: AuthPrincipal, job_id: str, page: int, page_size: int
    ) -> tuple[list[ExecutionAttemptORM], int]:
        eff_tenant = resolve_effective_tenant(principal)
        await self._get_tenant_scoped(
            ExecutionJobORM, entity_id=job_id, tenant_id=eff_tenant, resource_label="ExecutionJob"
        )
        return await paginate_query(
            self._session,
            model_cls=ExecutionAttemptORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
            sort_by="attempt_number",
            sort_order="asc",
            extra_filters=(ExecutionAttemptORM.job_id == job_id,),
        )

    async def register_engine(
        self,
        *,
        principal: AuthPrincipal,
        payload: dict[str, Any],
    ) -> ExecutionEngineORM:
        engine = ExecutionEngine.model_validate(payload)
        row = ExecutionEngineORM(
            engine_type=engine.engine_type,
            name=engine.name,
            version=engine.version,
            capabilities_json=[c.value for c in engine.capabilities],
            supported_connector_capabilities_json=[
                c.value for c in engine.supported_connector_capabilities
            ],
            is_active=engine.is_active,
        )
        self._session.add(row)
        await self._session.commit()
        return row

    async def list_engines(
        self, *, page: int, page_size: int
    ) -> tuple[list[ExecutionEngineORM], int]:
        return await paginate_query(
            self._session,
            model_cls=ExecutionEngineORM,
            page=page,
            page_size=page_size,
            sort_by="engine_type",
            sort_order="asc",
        )

    async def register_runtime(
        self, *, principal: AuthPrincipal, payload: dict[str, Any]
    ) -> RuntimeORM:
        rt = Runtime.model_validate(payload)
        row = RuntimeORM(
            id=rt.id,
            engine_type=rt.engine_type,
            image_repository=rt.image_repository,
            image_tag=rt.image_tag,
            image_digest=rt.image_digest,
            included_plugins_json=rt.included_plugins,
            cpu_limit=rt.cpu_limit,
            memory_limit_mb=rt.memory_limit_mb,
            is_approved=rt.is_approved,
        )
        self._session.add(row)
        await self._record_audit(
            tenant_id=None,
            actor_id=principal.subject,
            resource="runtime",
            resource_id=row.id,
            action="runtime:register",
        )
        await self._session.commit()
        return row

    async def list_runtimes(self, *, page: int, page_size: int) -> tuple[list[RuntimeORM], int]:
        return await paginate_query(
            self._session,
            model_cls=RuntimeORM,
            page=page,
            page_size=page_size,
        )

    async def record_worker_heartbeat(
        self,
        *,
        worker_id: str | None,
        hostname: str,
        queues: list[str],
        active_jobs: int,
    ) -> WorkerORM:
        wid = worker_id or _new_id("wrk")
        existing = (
            await self._session.execute(select(WorkerORM).where(WorkerORM.id == wid))
        ).scalar_one_or_none()
        if existing is None:
            existing = WorkerORM(
                id=wid,
                hostname=hostname,
                queues_json=queues,
                status="ONLINE",
                active_jobs=active_jobs,
                last_heartbeat_at=_utc_now(),
            )
            self._session.add(existing)
        else:
            existing.hostname = hostname
            existing.queues_json = queues
            existing.active_jobs = active_jobs
            existing.last_heartbeat_at = _utc_now()
        await self._session.commit()
        return existing

    async def list_workers(self, *, page: int, page_size: int) -> tuple[list[WorkerORM], int]:
        return await paginate_query(
            self._session,
            model_cls=WorkerORM,
            page=page,
            page_size=page_size,
            sort_by="last_heartbeat_at",
        )

    async def list_audit_events(
        self,
        *,
        principal: AuthPrincipal,
        tenant_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditEventORM], int]:
        eff_tenant = resolve_effective_tenant(principal, tenant_id)
        return await paginate_query(
            self._session,
            model_cls=AuditEventORM,
            tenant_id=eff_tenant,
            page=page,
            page_size=page_size,
            sort_by="occurred_at",
        )
