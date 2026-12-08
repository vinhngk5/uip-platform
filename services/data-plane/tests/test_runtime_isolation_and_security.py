"""Kiểm thử cô lập bảo mật Container, Allowlist Image/Digest & Cô lập sập Runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from uip_control_plane.config import ControlPlaneSettings
from uip_control_plane.main import create_app
from uip_core import JobState, Runtime, RuntimeContext, SystemRole
from uip_data_plane import (
    DataPlaneBase,
    RuntimeBackend,
    RuntimeContainerSpec,
    RuntimeExecutionResult,
    RuntimeManager,
    RuntimeSecurityError,
    WorkerManager,
    create_data_plane_sessionmaker,
)
from uip_engine_obsei import EngineRegistry


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _InspectableBackend:
    """Backend giả lập để kiểm chứng `RuntimeContainerSpec` và mô phỏng crash/timeout."""

    def __init__(self, *, exit_code: int = 0, timed_out: bool = False) -> None:
        self.captured_specs: list[RuntimeContainerSpec] = []
        self._exit_code = exit_code
        self._timed_out = timed_out

    def run_container(self, spec: RuntimeContainerSpec) -> RuntimeExecutionResult:
        self.captured_specs.append(spec)
        if self._timed_out:
            return RuntimeExecutionResult(
                exit_code=124,
                timed_out=True,
                logs="Timeout reached",
                error_code="RUNTIME_EXECUTION_TIMEOUT",
                error_message="Phiên chạy Runtime vượt quá thời gian cho phép.",
            )
        if self._exit_code != 0:
            return RuntimeExecutionResult(
                exit_code=self._exit_code,
                logs="SIGKILL OOM",
                error_code="RUNTIME_NON_ZERO_EXIT",
                error_message=f"Container Runtime thoát với mã lỗi {self._exit_code}.",
            )
        return RuntimeExecutionResult(exit_code=0, logs="OK")


def test_runtime_manager_enforces_allowlist_no_db_creds_and_hardening(tmp_path: Path) -> None:
    """Kiểm chứng allowlist image/digest, chặn DB Control Plane và hardening container spec."""
    approved_digest = f"sha256:{'a' * 64}"
    backend = _InspectableBackend()
    assert isinstance(backend, RuntimeBackend)
    manager = RuntimeManager(backend=backend, approved_digests={approved_digest})

    unapproved_rt = Runtime(
        engine_type="obsei",
        image_repository="uip/obsei-runtime",
        image_tag="1.1.1",
        image_digest=approved_digest,
        is_approved=False,
    )
    with pytest.raises(RuntimeSecurityError) as exc_unapproved:
        manager.validate_runtime_image(unapproved_rt)
    assert exc_unapproved.value.error_code == "RUNTIME_IMAGE_NOT_APPROVED"

    wrong_digest_rt = unapproved_rt.model_copy(
        update={"is_approved": True, "image_digest": f"sha256:{'b' * 64}"}
    )
    with pytest.raises(RuntimeSecurityError):
        manager.validate_runtime_image(wrong_digest_rt)

    approved_rt = unapproved_rt.model_copy(update={"is_approved": True})
    exec_dir = tmp_path / "rt_isolated"

    # Chặn truyền chuỗi kết nối DB của Control Plane vào container
    bad_ctx = RuntimeContext(
        runtime_id=approved_rt.id,
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        execution_dir=str(exec_dir),
        environment={"UIP_DATABASE_URL": "postgresql+asyncpg://uip:secret@postgres:5432/uip"},
    )
    with pytest.raises(RuntimeSecurityError) as exc_db:
        manager.build_container_spec(
            runtime=approved_rt,
            runtime_context=bad_ctx,
            command=["obsei", "run"],
        )
    assert exc_db.value.error_code == "FORBIDDEN_RUNTIME_CREDENTIAL"

    good_ctx = RuntimeContext(
        runtime_id=approved_rt.id,
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        execution_dir=str(exec_dir),
        environment={"OBSEI_DB_KEY": "runtime-isolated-db-key-16"},
    )
    res = manager.execute(
        runtime=approved_rt,
        runtime_context=good_ctx,
        command=["obsei", "run", "--config", "/var/lib/uip/runtime/obsei.yaml"],
        cleanup_after=True,
    )
    assert res.exit_code == 0
    assert len(backend.captured_specs) == 1

    spec = backend.captured_specs[0]
    assert spec.user == "10001:10001"
    assert spec.read_only is True
    assert spec.cap_drop == ["ALL"]
    assert spec.security_opt == ["no-new-privileges:true"]
    assert spec.network_mode == "none"
    assert "/var/run/docker.sock" not in spec.binds
    assert spec.environment["OBSEI_EGRESS_MODE"] == "air_gapped"
    # Thư mục tạm đã được dọn sạch sau khi chạy
    assert not exec_dir.exists()


@pytest.mark.anyio
async def test_runtime_crash_does_not_crash_control_plane(tmp_path: Path) -> None:
    """Chứng minh khi container Runtime sập (exit code 137), Control Plane vẫn sống bình thường."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'fault.db'}"
    cp_app = create_app(ControlPlaneSettings(database_url=db_url), auto_create_schema=True)
    dp_engine, dp_session_factory = create_data_plane_sessionmaker(db_url)
    digest = f"sha256:{'c' * 64}"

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
        adm_h = {"Authorization": f"Bearer {adm_tok}"}

        rt_id = (
            await client.post(
                "/api/v1/runtimes/",
                headers=adm_h,
                json={
                    "engine_type": "obsei",
                    "image_repository": "uip/obsei-runtime",
                    "image_tag": "1.1.1",
                    "image_digest": digest,
                    "is_approved": True,
                },
            )
        ).json()["id"]

        tnt_id = (
            await client.post(
                "/api/v1/tenants/",
                headers=adm_h,
                json={"slug": "fault-tnt", "name": "Fault Tenant"},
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
        pipe_id = (
            await client.post(
                "/api/v1/pipelines/",
                headers=h,
                json={
                    "workspace_id": wsp_id,
                    "name": "Crash Pipe",
                    "target_engine": "obsei",
                    "definition_payload": {},
                },
            )
        ).json()["id"]
        for action in ("validate", "deploy", "activate"):
            await client.post(f"/api/v1/pipelines/{pipe_id}/{action}", headers=h)

        job_id = (
            await client.post(
                f"/api/v1/pipelines/{pipe_id}/jobs",
                headers={**h, "Idempotency-Key": "crash-test-1"},
            )
        ).json()["id"]

        # Runtime container bị sập OOM (exit_code=137)
        crashing_manager = RuntimeManager(
            backend=_InspectableBackend(exit_code=137),
            approved_digests={digest},
        )
        worker = WorkerManager(
            dp_session_factory,
            engine_registry=EngineRegistry(),
            runtime_manager=crashing_manager,
            runtime_base_dir=tmp_path / "rt",
        )
        result_job = await worker.execute_job(job_id, runtime_id=rt_id)
        assert result_job.state == JobState.RETRYING.value

        # Control Plane vẫn sống khỏe mạnh và trả đầy đủ chi tiết lỗi Attempt
        health = await client.get("/api/v1/health/live")
        assert health.status_code == 200
        attempts: dict[str, Any] = (
            await client.get(f"/api/v1/jobs/{job_id}/attempts", headers=h)
        ).json()
        assert attempts["items"][0]["exit_code"] == 137
        assert attempts["items"][0]["state"] == "FAILED"

    await dp_engine.dispose()
