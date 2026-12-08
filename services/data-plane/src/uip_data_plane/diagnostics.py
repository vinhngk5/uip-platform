"""Ephemeral Diagnostic Runner xử lý `verify_connection` cô lập thay cho Control Plane."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from uip_core import (
    ConnectionCheckResult,
    PluginNotApprovedError,
    PluginState,
    SecretProvider,
    is_plugin_executable,
)
from uip_plugin_sdk import PluginRegistry

from uip_data_plane.db_models import (
    ConnectionDB,
    ConnectorDefinitionDB,
    DiagnosticTaskDB,
    PluginVersionDB,
    SecretReferenceDB,
)


class EphemeralDiagnosticRunner:
    """Bộ chạy tác vụ chẩn đoán ngắn hạn (`verify_connection`) trong Data Plane cô lập.

    Mục đích:
        Thay thế hoàn toàn việc chạy code connector trong tiến trình API của Control Plane:
        kiểm tra plugin phải ở trạng thái `ENABLED`, phân giải `SecretReference` qua
        `SecretProvider`, gọi `verify_connection()` trong giới hạn timeout ngắn và cập nhật kết quả.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        plugin_registry: PluginRegistry,
        secret_provider: SecretProvider | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._session_factory = session_factory
        self._plugin_registry = plugin_registry
        self._secret_provider = secret_provider
        self._timeout_seconds = timeout_seconds

    async def run_verify_task(self, diagnostic_task_id: str) -> DiagnosticTaskDB:
        """Thực thi `DiagnosticTask` và cập nhật kết quả chẩn đoán vào DB."""
        async with self._session_factory() as session:
            task = (
                await session.execute(
                    select(DiagnosticTaskDB).where(DiagnosticTaskDB.id == diagnostic_task_id)
                )
            ).scalar_one_or_none()
            if task is None:
                raise LookupError(f"Không tìm thấy DiagnosticTask '{diagnostic_task_id}'.")

            task.status = "RUNNING"
            await session.commit()

            conn = (
                await session.execute(
                    select(ConnectionDB).where(
                        ConnectionDB.id == task.connection_id,
                        ConnectionDB.tenant_id == task.tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if conn is None:
                task.status = "FAILED"
                task.result_ok = False
                task.error_code = "CONNECTION_NOT_FOUND"
                task.result_message = "Không tìm thấy kết nối cần kiểm tra."
                task.finished_at = datetime.now(UTC)
                await session.commit()
                return task

            try:
                conn_def = (
                    await session.execute(
                        select(ConnectorDefinitionDB).where(
                            ConnectorDefinitionDB.id == conn.connector_definition_id
                        )
                    )
                ).scalar_one_or_none()
                if conn_def is None:
                    raise LookupError(
                        f"Không tìm thấy ConnectorDefinition '{conn.connector_definition_id}'."
                    )

                pv = (
                    await session.execute(
                        select(PluginVersionDB).where(
                            PluginVersionDB.id == conn_def.plugin_version_id
                        )
                    )
                ).scalar_one_or_none()
                if pv is not None and not is_plugin_executable(PluginState(pv.state)):
                    raise PluginNotApprovedError(
                        message=(f"Plugin '{pv.plugin_id}@{pv.version}' chưa ở trạng thái ENABLED.")
                    )

                resolved_secrets: dict[str, str] = {}
                if conn.secret_ref_ids_json and self._secret_provider is not None:
                    refs = (
                        (
                            await session.execute(
                                select(SecretReferenceDB).where(
                                    SecretReferenceDB.id.in_(conn.secret_ref_ids_json),
                                    SecretReferenceDB.tenant_id == conn.tenant_id,
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for ref in refs:
                        resolved_secrets[ref.secret_key] = self._secret_provider.resolve(
                            ref.secret_key,
                            tenant_id=conn.tenant_id,
                            version=ref.version,
                        )

                sdk_def = self._plugin_registry.find_definition_by_connector_id(
                    conn_def.connector_id
                )
                endpoint_cfg: dict[str, Any] = dict(conn.endpoint_config_json)
                if conn_def.direction == "SOURCE":
                    source_conn = self._plugin_registry.instantiate_source(sdk_def.id)
                    check_result: ConnectionCheckResult = await asyncio.wait_for(
                        asyncio.to_thread(
                            source_conn.verify_connection,
                            endpoint_cfg,
                            resolved_secrets or None,
                        ),
                        timeout=self._timeout_seconds,
                    )
                else:
                    sink_conn = self._plugin_registry.instantiate_sink(sdk_def.id)
                    check_result = await asyncio.wait_for(
                        asyncio.to_thread(
                            sink_conn.verify_connection,
                            endpoint_cfg,
                            resolved_secrets or None,
                        ),
                        timeout=self._timeout_seconds,
                    )

                now = datetime.now(UTC)
                task.status = "SUCCEEDED" if check_result.ok else "FAILED"
                task.result_ok = check_result.ok
                task.result_message = check_result.message
                task.error_code = check_result.error_code
                task.details_json = dict(check_result.details)
                task.finished_at = now

                conn.last_verified_at = now
                conn.last_health_status = "HEALTHY" if check_result.ok else "UNHEALTHY"
                conn.updated_at = now

            except TimeoutError:
                now = datetime.now(UTC)
                task.status = "FAILED"
                task.result_ok = False
                task.error_code = "DIAGNOSTIC_TIMEOUT"
                task.result_message = "Tác vụ kiểm tra kết nối vượt quá thời gian cho phép."
                task.finished_at = now
                conn.last_verified_at = now
                conn.last_health_status = "UNHEALTHY"
            except Exception as exc:
                now = datetime.now(UTC)
                task.status = "FAILED"
                task.result_ok = False
                task.error_code = getattr(exc, "error_code", "DIAGNOSTIC_EXECUTION_ERROR")
                task.result_message = getattr(exc, "message", str(exc))
                task.finished_at = now
                conn.last_verified_at = now
                conn.last_health_status = "UNHEALTHY"

            await session.commit()
            return task
