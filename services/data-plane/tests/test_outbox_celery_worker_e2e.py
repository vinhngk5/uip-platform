"""Kiểm thử E2E Control Plane -> Outbox -> Celery -> Worker/Diagnostics -> DB trạng thái."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import httpx
import pytest
from obsei.store import httpfs_installed
from sqlalchemy import select
from uip_control_plane.config import ControlPlaneSettings
from uip_control_plane.main import create_app
from uip_core import (
    ConnectorDefinition,
    ConnectorInstance,
    JobState,
    SecretResolutionError,
    SinkConnector,
    SourceConnector,
    SystemRole,
)
from uip_data_plane import (
    DataPlaneBase,
    DataPlaneSettings,
    DeadLetterRecordDB,
    EphemeralDiagnosticRunner,
    FailureKind,
    OutboxEventDB,
    OutboxRelay,
    TenantQuotaExceededError,
    WorkerManager,
    classify_failure,
    compute_backoff_delay,
    create_celery_app,
    create_data_plane_sessionmaker,
)
from uip_engine_obsei import EngineRegistry, MockEngineAdapter, ObseiEngineAdapter
from uip_plugin_builtin_core.connectors import CsvSourceConnector, JsonlSinkConnector
from uip_plugin_builtin_core.plugin import register_plugin
from uip_plugin_sdk import PluginRegistry


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _TestSecretProvider:
    @property
    def provider_name(self) -> str:
        return "test_env"

    def __init__(self, data: dict[str, str]) -> None:
        self._data = data

    def resolve(self, secret_key: str, *, tenant_id: str, version: str = "latest") -> str:
        val = self._data.get(f"{tenant_id}:{secret_key}")
        if val is None:
            raise SecretResolutionError(message=f"Thiếu secret '{secret_key}'.")
        return val

    def exists(self, secret_key: str, *, tenant_id: str) -> bool:
        return f"{tenant_id}:{secret_key}" in self._data


def _enable_builtin_plugin_sdk() -> tuple[PluginRegistry, dict[str, ConnectorDefinition]]:
    sdk_reg = PluginRegistry()
    pkg = register_plugin()
    pv = sdk_reg.register_package(
        pkg,
        artifact_uri="s3://uip-wheels/uip_plugin_builtin_core-0.1.0.whl",
        artifact_sha256="a" * 64,
    )
    sdk_reg.validate_version(pv.plugin_id, pv.version)
    sdk_reg.approve_version(pv.plugin_id, pv.version, actor_id="admin")
    sdk_reg.install_version(pv.plugin_id, pv.version)
    sdk_reg.enable_version(pv.plugin_id, pv.version)
    defs = {d.connector_id: d for d in sdk_reg.list_connector_definitions()}
    return sdk_reg, defs


@pytest.mark.anyio
async def test_e2e_control_plane_outbox_celery_obsei_and_diagnostics(tmp_path: Path) -> None:
    """Kiểm thử toàn trình Job Pipeline và `verify_connection` giữa Control Plane & Data Plane."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'e2e.db'}"
    cp_app = create_app(ControlPlaneSettings(database_url=db_url), auto_create_schema=True)

    dp_engine, dp_session_factory = create_data_plane_sessionmaker(db_url)
    celery_app = create_celery_app(DataPlaneSettings(database_url=db_url, celery_always_eager=True))
    dispatched_events: list[tuple[str, dict[str, Any]]] = []

    def _capture_and_celery(event_type: str, payload: dict[str, Any]) -> None:
        dispatched_events.append((event_type, payload))
        task_name = (
            "uip.data_plane.run_diagnostic"
            if event_type == "connection.verify_requested"
            else "uip.data_plane.execute_job"
        )
        celery_app.tasks[task_name].delay(payload)

    sdk_reg, _ = _enable_builtin_plugin_sdk()
    src_dir = tmp_path / "csv_in"
    out_dir = tmp_path / "jsonl_out"
    src_dir.mkdir()
    (src_dir / "feedback.csv").write_text("id,text\n1,Sản phẩm tốt\n", encoding="utf-8")

    def _resolve_connector(inst: ConnectorInstance) -> SourceConnector | SinkConnector:
        if inst.connector_definition_id == "csv-source":
            return CsvSourceConnector()
        return JsonlSinkConnector()

    async with (
        cp_app.router.lifespan_context(cp_app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cp_app),
            base_url="http://testserver",
        ) as client,
    ):
        async with dp_engine.begin() as conn:
            await conn.run_sync(DataPlaneBase.metadata.create_all)

        admin_token = (
            await client.post(
                "/api/v1/auth/token",
                json={
                    "subject": "admin",
                    "tenant_id": None,
                    "roles": [SystemRole.PLATFORM_ADMIN.value],
                },
            )
        ).json()["access_token"]
        adm_h = {"Authorization": f"Bearer {admin_token}"}

        tenant_id = (
            await client.post(
                "/api/v1/tenants/",
                headers=adm_h,
                json={"slug": "e2e-vn", "name": "E2E Tenant", "max_concurrent_jobs": 2},
            )
        ).json()["id"]

        # Đăng ký plugin & đưa tới ENABLED qua Control Plane API
        manifest_payload = register_plugin().manifest.model_dump(mode="json")
        await client.post(
            "/api/v1/plugins/",
            headers=adm_h,
            json={
                "manifest": manifest_payload,
                "artifact_uri": "s3://uip-wheels/builtin.whl",
                "artifact_sha256": "a" * 64,
            },
        )
        for step in ("validate", "approve", "install", "enable"):
            await client.post(
                f"/api/v1/plugins/uip.builtin.core/versions/0.1.0/{step}",
                headers=adm_h,
            )

        defs = (await client.get("/api/v1/connectors/definitions", headers=adm_h)).json()["items"]
        csv_def_id = next(d["id"] for d in defs if d["connector_id"] == "csv-source")

        dev_token = (
            await client.post(
                "/api/v1/auth/token",
                json={
                    "subject": "dev_e2e",
                    "tenant_id": tenant_id,
                    "roles": [SystemRole.TENANT_ADMIN.value],
                },
            )
        ).json()["access_token"]
        dev_h = {"Authorization": f"Bearer {dev_token}"}

        wsp_id = (
            await client.post(
                "/api/v1/workspaces/",
                headers=dev_h,
                json={"slug": "wsp-e2e", "name": "Workspace E2E"},
            )
        ).json()["id"]

        # 1. Kiểm tra luồng verify_connection qua Outbox -> EphemeralDiagnosticRunner
        conn_id = (
            await client.post(
                "/api/v1/connections/",
                headers=dev_h,
                json={
                    "workspace_id": wsp_id,
                    "name": "Kết nối CSV nội bộ",
                    "connector_definition_id": csv_def_id,
                    "endpoint_config": {"base_dir": str(src_dir), "file_path": "feedback.csv"},
                },
            )
        ).json()["id"]

        diag_resp = await client.post(f"/api/v1/connections/{conn_id}/verify", headers=dev_h)
        assert diag_resp.status_code == 202
        diag_id = diag_resp.json()["id"]

        # 2. Tạo Pipeline ACTIVE và submit Job
        pipe_def_payload = {
            "inputs": [
                {
                    "tenant_id": tenant_id,
                    "workspace_id": wsp_id,
                    "connector_definition_id": "csv-source",
                    "name": "csv_in",
                    "direction": "SOURCE",
                    "config": {
                        "base_dir": str(src_dir),
                        "file_path": "feedback.csv",
                        "id_column": "id",
                    },
                }
            ],
            "outputs": [
                {
                    "tenant_id": tenant_id,
                    "workspace_id": wsp_id,
                    "connector_definition_id": "jsonl-sink",
                    "name": "jsonl_out",
                    "direction": "SINK",
                    "config": {"base_dir": str(out_dir), "file_path": "out.jsonl"},
                }
            ],
        }
        pipe_id = (
            await client.post(
                "/api/v1/pipelines/",
                headers=dev_h,
                json={
                    "workspace_id": wsp_id,
                    "name": "E2E Pipeline",
                    "target_engine": "obsei",
                    "definition_payload": pipe_def_payload,
                },
            )
        ).json()["id"]
        for action in ("validate", "deploy", "activate"):
            await client.post(f"/api/v1/pipelines/{pipe_id}/{action}", headers=dev_h)

        job_resp = await client.post(
            f"/api/v1/pipelines/{pipe_id}/jobs",
            headers={**dev_h, "Idempotency-Key": "e2e-job-1"},
        )
        assert job_resp.status_code == 202
        job_id = job_resp.json()["id"]

        # 3. OutboxRelay quét và phát hành sang Celery
        relay = OutboxRelay(dp_session_factory, dispatcher=_capture_and_celery)
        relay_summary = await relay.poll_and_dispatch_once()
        assert relay_summary.published == 2
        assert {e[0] for e in dispatched_events} == {
            "connection.verify_requested",
            "job.execution_requested",
        }

        # Quét lại không được phát hành trùng
        assert (await relay.poll_and_dispatch_once()).published == 0

        # 4. Chạy EphemeralDiagnosticRunner
        diag_runner = EphemeralDiagnosticRunner(dp_session_factory, plugin_registry=sdk_reg)
        await diag_runner.run_verify_task(diag_id)

        diag_check = (await client.get(f"/api/v1/jobs/diagnostics/{diag_id}", headers=dev_h)).json()
        assert diag_check["status"] == "SUCCEEDED"
        assert diag_check["result_ok"] is True

        conn_check = (await client.get(f"/api/v1/connections/{conn_id}", headers=dev_h)).json()
        assert conn_check["last_health_status"] == "HEALTHY"

        # 5. Chạy WorkerManager với ObseiEngineAdapter thực tế
        secret_provider = _TestSecretProvider(
            {f"{tenant_id}:obsei_db_key": "e2e-unique-obsei-db-key-32-chars"}
        )
        eng_reg = EngineRegistry()
        eng_reg.register(
            ObseiEngineAdapter(
                connector_resolver=_resolve_connector,
                secret_provider=secret_provider,
                allow_unencrypted_store=not httpfs_installed(),
            ),
            name="Obsei",
            version="1.1.1",
        )
        worker = WorkerManager(
            dp_session_factory,
            engine_registry=eng_reg,
            secret_provider=secret_provider,
            runtime_base_dir=tmp_path / "runtimes",
        )
        await worker.send_heartbeat(active_jobs=1)
        await worker.execute_job(job_id)

        job_after = (await client.get(f"/api/v1/jobs/{job_id}", headers=dev_h)).json()
        assert job_after["state"] == JobState.SUCCEEDED.value

        attempts = (await client.get(f"/api/v1/jobs/{job_id}/attempts", headers=dev_h)).json()
        assert attempts["total"] == 1
        assert attempts["items"][0]["records_written"] == 1

        delivered = (out_dir / "out.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(delivered) == 1
        assert json.loads(delivered[0])["payload"]["text"] == "Sản phẩm tốt"

    await dp_engine.dispose()


@pytest.mark.anyio
async def test_retry_backoff_dlq_and_tenant_concurrency_quota(tmp_path: Path) -> None:
    """Kiểm chứng retry exponential backoff + jitter, Dead-Letter và hạn mức Tenant."""
    # 1. Xác minh exponential backoff + jitter
    rng = random.Random(42)
    d0 = compute_backoff_delay(0, base_delay_seconds=2.0, max_delay_seconds=30.0, rng=rng)
    d1 = compute_backoff_delay(1, base_delay_seconds=2.0, max_delay_seconds=30.0, rng=rng)
    d2 = compute_backoff_delay(2, base_delay_seconds=2.0, max_delay_seconds=30.0, rng=rng)
    assert 2.0 <= d0 <= 2.5
    assert 4.0 <= d1 <= 5.0
    assert 8.0 <= d2 <= 10.0

    assert classify_failure("SSRF_URL_BLOCKED") == FailureKind.PERMANENT
    assert classify_failure("TRANSIENT_NETWORK_ERROR") == FailureKind.TRANSIENT

    db_url = f"sqlite+aiosqlite:///{tmp_path / 'retry.db'}"
    cp_app = create_app(ControlPlaneSettings(database_url=db_url), auto_create_schema=True)
    dp_engine, dp_session_factory = create_data_plane_sessionmaker(db_url)

    async with (
        cp_app.router.lifespan_context(cp_app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cp_app),
            base_url="http://testserver",
        ) as client,
    ):
        async with dp_engine.begin() as conn:
            await conn.run_sync(DataPlaneBase.metadata.create_all)

        adm_tok = (
            await client.post(
                "/api/v1/auth/token",
                json={
                    "subject": "adm",
                    "tenant_id": None,
                    "roles": [SystemRole.PLATFORM_ADMIN.value],
                },
            )
        ).json()["access_token"]
        tnt_id = (
            await client.post(
                "/api/v1/tenants/",
                headers={"Authorization": f"Bearer {adm_tok}"},
                json={"slug": "quota-tnt", "name": "Quota Tenant", "max_concurrent_jobs": 1},
            )
        ).json()["id"]
        dev_tok = (
            await client.post(
                "/api/v1/auth/token",
                json={
                    "subject": "dev",
                    "tenant_id": tnt_id,
                    "roles": [SystemRole.TENANT_ADMIN.value],
                },
            )
        ).json()["access_token"]
        h = {"Authorization": f"Bearer {dev_tok}"}

        wsp_id = (
            await client.post("/api/v1/workspaces/", headers=h, json={"slug": "w1", "name": "W1"})
        ).json()["id"]
        src_dummy = {
            "inputs": [
                {
                    "tenant_id": tnt_id,
                    "workspace_id": wsp_id,
                    "connector_definition_id": "csv-source",
                    "name": "s1",
                    "direction": "SOURCE",
                }
            ]
        }
        pipe_id = (
            await client.post(
                "/api/v1/pipelines/",
                headers=h,
                json={
                    "workspace_id": wsp_id,
                    "name": "Fail Pipe",
                    "target_engine": "mock",
                    "definition_payload": src_dummy,
                },
            )
        ).json()["id"]
        for action in ("validate", "deploy", "activate"):
            await client.post(f"/api/v1/pipelines/{pipe_id}/{action}", headers=h)

        job_id = (
            await client.post(
                f"/api/v1/pipelines/{pipe_id}/jobs",
                headers={**h, "Idempotency-Key": "retry-1"},
            )
        ).json()["id"]

        # Đặt max_retries=1 để test 1 lần RETRYING -> lần 2 FAILED + Dead-Letter
        async with dp_session_factory() as s:
            from uip_data_plane.db_models import ExecutionJobDB

            j = (
                await s.execute(select(ExecutionJobDB).where(ExecutionJobDB.id == job_id))
            ).scalar_one()
            j.max_retries = 1
            await s.commit()

        failing_reg = EngineRegistry()
        failing_reg.register(
            MockEngineAdapter(simulate_failure_message="Mất kết nối tạm thời tới API nguồn."),
            name="Mock",
            version="0.1.0",
        )
        worker = WorkerManager(
            dp_session_factory,
            engine_registry=failing_reg,
            runtime_base_dir=tmp_path / "rt",
        )

        # Lần 1 -> RETRYING
        res1 = await worker.execute_job(job_id)
        assert res1.state == JobState.RETRYING.value
        assert res1.retry_count == 1

        # Lần 2 vượt max_retries -> FAILED + ghi DeadLetterRecordDB + Outbox DEAD_LETTER
        res2 = await worker.execute_job(job_id)
        assert res2.state == JobState.FAILED.value

        async with dp_session_factory() as s:
            dlqs = list((await s.execute(select(DeadLetterRecordDB))).scalars().all())
            assert len(dlqs) == 1
            assert dlqs[0].job_id == job_id
            outbox = (
                await s.execute(select(OutboxEventDB).where(OutboxEventDB.aggregate_id == job_id))
            ).scalar_one()
            assert outbox.status == "DEAD_LETTER"

        # Test Tenant Concurrency Quota (max_concurrent_jobs = 1)
        job_running = (
            await client.post(
                f"/api/v1/pipelines/{pipe_id}/jobs",
                headers={**h, "Idempotency-Key": "quota-running"},
            )
        ).json()["id"]
        job_blocked = (
            await client.post(
                f"/api/v1/pipelines/{pipe_id}/jobs",
                headers={**h, "Idempotency-Key": "quota-blocked"},
            )
        ).json()["id"]
        async with dp_session_factory() as s:
            from uip_data_plane.db_models import ExecutionJobDB

            jr = (
                await s.execute(select(ExecutionJobDB).where(ExecutionJobDB.id == job_running))
            ).scalar_one()
            jr.state = JobState.RUNNING.value
            await s.commit()

        with pytest.raises(TenantQuotaExceededError) as exc_info:
            await worker.execute_job(job_blocked)
        assert exc_info.value.error_code == "TENANT_CONCURRENCY_QUOTA_EXCEEDED"

    await dp_engine.dispose()
