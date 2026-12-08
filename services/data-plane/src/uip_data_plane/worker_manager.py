"""Worker Manager điều phối chạy `ExecutionJob`, Retry Backoff/Jitter, Quota & DLQ."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from uip_core import (
    AttemptState,
    JobState,
    PipelineDefinition,
    Runtime,
    RuntimeContext,
    SecretProvider,
    UIPCoreError,
    validate_job_transition,
)
from uip_engine_obsei import EngineRegistry

from uip_data_plane.db_models import (
    DeadLetterRecordDB,
    ExecutionAttemptDB,
    ExecutionJobDB,
    OutboxEventDB,
    PipelineDefinitionDB,
    RuntimeDB,
    TenantDB,
    WorkerDB,
)
from uip_data_plane.reliability import (
    FailureKind,
    TenantQuotaExceededError,
    classify_failure,
    compute_backoff_delay,
)
from uip_data_plane.runtime_manager import RuntimeManager


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class WorkerManager:
    """Bộ điều phối thực thi Job phân tán của Data Plane, độc lập hoàn toàn với Control Plane.

    Mục đích:
        Quản lý vòng đời `ExecutionJob` và `ExecutionAttempt`, kiểm tra hạn mức đồng thời
        theo Tenant, phân loại lỗi tạm thời/vĩnh viễn, tính toán thử lại exponential backoff
        kèm jitter, ghi nhận Dead-Letter và cô lập sự cố của Runtime khỏi Control Plane.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        engine_registry: EngineRegistry,
        runtime_manager: RuntimeManager | None = None,
        secret_provider: SecretProvider | None = None,
        runtime_base_dir: str | Path = "/tmp/uip-runtimes",
        worker_id: str | None = None,
        hostname: str = "uip-worker-1",
    ) -> None:
        self._session_factory = session_factory
        self._engine_registry = engine_registry
        self._runtime_manager = runtime_manager
        self._secret_provider = secret_provider
        self._runtime_base_dir = Path(runtime_base_dir)
        self._worker_id = worker_id or _new_id("wrk")
        self._hostname = hostname

    async def send_heartbeat(self, *, active_jobs: int = 0) -> WorkerDB:
        """Ghi nhận heartbeat của Worker vào bảng `workers`."""
        async with self._session_factory() as session:
            row = (
                await session.execute(select(WorkerDB).where(WorkerDB.id == self._worker_id))
            ).scalar_one_or_none()
            if row is None:
                row = WorkerDB(
                    id=self._worker_id,
                    hostname=self._hostname,
                    queues_json=["pipeline_jobs", "diagnostics"],
                    status="ONLINE",
                    active_jobs=active_jobs,
                    last_heartbeat_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.status = "ONLINE"
                row.active_jobs = active_jobs
                row.last_heartbeat_at = datetime.now(UTC)
            await session.commit()
            return row

    async def execute_job(
        self,
        job_id: str,
        *,
        runtime_id: str | None = None,
        container_command: list[str] | None = None,
        extra_env: dict[str, str] | None = None,
        timeout_seconds: float = 300.0,
    ) -> ExecutionJobDB:
        """Thực thi một `ExecutionJob` với cô lập lỗi, quota Tenant và retry/DLQ."""
        async with self._session_factory() as session:
            job = (
                await session.execute(select(ExecutionJobDB).where(ExecutionJobDB.id == job_id))
            ).scalar_one_or_none()
            if job is None:
                raise LookupError(f"Không tìm thấy ExecutionJob '{job_id}'.")

            if job.state in (
                JobState.SUCCEEDED.value,
                JobState.FAILED.value,
                JobState.CANCELLED.value,
            ):
                return job

            # Nếu Job còn ở CREATED hoặc RETRYING thì chuyển hợp lệ về QUEUED -> RUNNING
            current_state = JobState(job.state)
            if current_state in (JobState.CREATED, JobState.RETRYING):
                current_state = validate_job_transition(current_state, JobState.QUEUED)
                job.state = current_state.value

            # Kiểm tra hạn mức chạy đồng thời của Tenant
            tenant = (
                await session.execute(select(TenantDB).where(TenantDB.id == job.tenant_id))
            ).scalar_one_or_none()
            max_concurrent = tenant.max_concurrent_jobs if tenant is not None else 10
            running_count = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(ExecutionJobDB)
                        .where(
                            ExecutionJobDB.tenant_id == job.tenant_id,
                            ExecutionJobDB.state == JobState.RUNNING.value,
                        )
                    )
                ).scalar_one()
            )
            if running_count >= max_concurrent:
                raise TenantQuotaExceededError(
                    message=(
                        f"Tenant '{job.tenant_id}' đã đạt giới hạn {max_concurrent} "
                        "Job chạy đồng thời."
                    ),
                    details={"tenant_id": job.tenant_id, "limit": max_concurrent},
                )

            job.state = validate_job_transition(current_state, JobState.RUNNING).value
            if job.started_at is None:
                job.started_at = datetime.now(UTC)

            attempt = ExecutionAttemptDB(
                id=_new_id("att"),
                job_id=job.id,
                tenant_id=job.tenant_id,
                attempt_number=job.retry_count + 1,
                worker_id=self._worker_id,
                runtime_id=runtime_id,
                state=AttemptState.RUNNING.value,
                started_at=datetime.now(UTC),
            )
            session.add(attempt)
            await session.commit()

            # Đọc định nghĩa Pipeline & Runtime (nếu chạy qua Docker container)
            pipe_row = (
                await session.execute(
                    select(PipelineDefinitionDB).where(
                        PipelineDefinitionDB.id == job.pipeline_id,
                        PipelineDefinitionDB.tenant_id == job.tenant_id,
                    )
                )
            ).scalar_one_or_none()

            exec_dir = self._runtime_base_dir / job.id / attempt.id
            exec_dir.mkdir(parents=True, exist_ok=True)
            env = dict(extra_env or {})
            if (
                self._secret_provider is not None
                and "OBSEI_DB_KEY" not in env
                and self._secret_provider.exists("obsei_db_key", tenant_id=job.tenant_id)
            ):
                env["OBSEI_DB_KEY"] = self._secret_provider.resolve(
                    "obsei_db_key", tenant_id=job.tenant_id
                )

            runtime_ctx = RuntimeContext(
                runtime_id=runtime_id or "rtm_local",
                tenant_id=job.tenant_id,
                workspace_id=job.workspace_id,
                execution_dir=str(exec_dir),
                environment=env,
                timeout_seconds=int(timeout_seconds),
            )

            try:
                if runtime_id is not None and self._runtime_manager is not None:
                    rt_row = (
                        await session.execute(select(RuntimeDB).where(RuntimeDB.id == runtime_id))
                    ).scalar_one_or_none()
                    if rt_row is None:
                        raise LookupError(f"Không tìm thấy Runtime '{runtime_id}'.")
                    rt_domain = Runtime(
                        id=rt_row.id,
                        engine_type=rt_row.engine_type,
                        image_repository=rt_row.image_repository,
                        image_tag=rt_row.image_tag,
                        image_digest=rt_row.image_digest,
                        included_plugins=list(rt_row.included_plugins_json),
                        cpu_limit=rt_row.cpu_limit,
                        memory_limit_mb=rt_row.memory_limit_mb,
                        is_approved=rt_row.is_approved,
                    )
                    rt_res = await asyncio.to_thread(
                        self._runtime_manager.execute,
                        runtime=rt_domain,
                        runtime_context=runtime_ctx,
                        command=container_command or ["python", "-m", "uip_engine_obsei"],
                    )
                    attempt.exit_code = rt_res.exit_code
                    if rt_res.exit_code != 0:
                        raise UIPCoreError(
                            message=rt_res.error_message or "Runtime thất bại.",
                            error_code=rt_res.error_code or "RUNTIME_NON_ZERO_EXIT",
                        )
                    records_read = 0
                    records_written = 0
                else:
                    if pipe_row is None:
                        raise LookupError(f"Không tìm thấy Pipeline '{job.pipeline_id}'.")
                    raw_def: dict[str, Any] = dict(pipe_row.definition_json)
                    pipeline_obj = PipelineDefinition.model_validate(
                        {
                            "id": pipe_row.id,
                            "tenant_id": pipe_row.tenant_id,
                            "workspace_id": pipe_row.workspace_id,
                            "name": pipe_row.name,
                            "version": job.pipeline_version,
                            "target_engine": job.engine_type,
                            **raw_def,
                        }
                    )
                    registered = self._engine_registry.get(job.engine_type)
                    exec_status = await asyncio.wait_for(
                        asyncio.to_thread(
                            registered.adapter.submit_execution,
                            job.id,
                            pipeline_obj,
                            runtime_ctx,
                        ),
                        timeout=timeout_seconds,
                    )
                    if exec_status.state == JobState.FAILED:
                        raise UIPCoreError(
                            message=exec_status.message or "Engine trả trạng thái FAILED.",
                            error_code=exec_status.error_code or "ENGINE_EXECUTION_ERROR",
                        )
                    attempt.exit_code = 0
                    records_read = exec_status.records_read
                    records_written = exec_status.records_written

                now = datetime.now(UTC)
                attempt.state = AttemptState.SUCCEEDED.value
                attempt.records_read = records_read
                attempt.records_written = records_written
                attempt.finished_at = now

                job.state = validate_job_transition(JobState.RUNNING, JobState.SUCCEEDED).value
                job.finished_at = now

            except Exception as exc:
                now = datetime.now(UTC)
                err_code = getattr(exc, "error_code", "RUNTIME_EXECUTION_ERROR")
                err_msg = getattr(exc, "message", str(exc))
                failure_kind = classify_failure(err_code, exc)

                attempt.state = AttemptState.FAILED.value
                attempt.error_code = err_code
                attempt.error_message = err_msg
                attempt.finished_at = now

                if failure_kind == FailureKind.TRANSIENT and job.retry_count < job.max_retries:
                    delay = compute_backoff_delay(job.retry_count)
                    job.state = validate_job_transition(JobState.RUNNING, JobState.RETRYING).value
                    job.retry_count += 1
                    job.error_code = err_code
                    job.error_message = f"{err_msg} (sẽ thử lại sau {delay}s)."
                else:
                    job.state = validate_job_transition(JobState.RUNNING, JobState.FAILED).value
                    job.error_code = err_code
                    job.error_message = err_msg
                    job.finished_at = now

                    outbox = (
                        await session.execute(
                            select(OutboxEventDB).where(
                                OutboxEventDB.aggregate_id == job.id,
                                OutboxEventDB.event_type == "job.execution_requested",
                            )
                        )
                    ).scalar_one_or_none()
                    if outbox is not None:
                        outbox.status = "DEAD_LETTER"

                    session.add(
                        DeadLetterRecordDB(
                            id=_new_id("dlq"),
                            tenant_id=job.tenant_id,
                            job_id=job.id,
                            outbox_event_id=outbox.id if outbox is not None else None,
                            failure_kind=failure_kind.value,
                            error_code=err_code,
                            error_message=err_msg,
                            payload_json={
                                "pipeline_id": job.pipeline_id,
                                "pipeline_version": job.pipeline_version,
                                "retry_count": job.retry_count,
                            },
                        )
                    )

            await session.commit()
            return job
