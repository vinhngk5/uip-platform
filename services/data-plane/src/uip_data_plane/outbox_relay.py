"""Outbox Relay đọc `outbox_events` từ PostgreSQL và phát hành sang Celery/Redis."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from celery import Celery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from uip_core import JobState, validate_job_transition

from uip_data_plane.db_models import ExecutionJobDB, OutboxEventDB

EventDispatcher = Callable[[str, dict[str, Any]], None]


@dataclass(frozen=True)
class RelayBatchSummary:
    """Thống kê một chu kỳ quét và phát hành của `OutboxRelay`."""

    fetched: int
    published: int
    skipped: int


class OutboxRelay:
    """Tiến trình chuyển tiếp sự kiện từ Transactional Outbox sang Celery/Redis.

    Mục đích:
        Đọc các bản ghi `PENDING` (sử dụng `FOR UPDATE SKIP LOCKED` trên PostgreSQL),
        chuyển `ExecutionJob` sang trạng thái `QUEUED`, phát hành vào hàng đợi Celery tương ứng
        và đánh dấu `OutboxEvent` là `PUBLISHED`.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        celery_app: Celery | None = None,
        dispatcher: EventDispatcher | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._celery_app = celery_app
        self._dispatcher = dispatcher

    def _dispatch_to_broker(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._dispatcher is not None:
            self._dispatcher(event_type, payload)
            return
        if self._celery_app is None:
            return
        if event_type == "connection.verify_requested":
            task_name = "uip.data_plane.run_diagnostic"
            queue_name = "diagnostics"
        elif event_type == "job.execution_requested":
            task_name = "uip.data_plane.execute_job"
            queue_name = "pipeline_jobs"
        else:
            return

        if self._celery_app.conf.task_always_eager and task_name in self._celery_app.tasks:
            self._celery_app.tasks[task_name].delay(payload)
        else:
            self._celery_app.send_task(task_name, args=[payload], queue=queue_name)

    async def poll_and_dispatch_once(self, *, limit: int = 50) -> RelayBatchSummary:
        """Quét một lô sự kiện `PENDING`, cập nhật trạng thái và đẩy vào broker."""
        published = 0
        skipped = 0
        async with self._session_factory() as session:
            stmt = (
                select(OutboxEventDB)
                .where(OutboxEventDB.status == "PENDING")
                .order_by(OutboxEventDB.created_at.asc())
                .limit(limit)
            )
            bind = session.get_bind()
            if bind is not None and bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)

            events = list((await session.execute(stmt)).scalars().all())
            for event in events:
                if event.status != "PENDING":
                    skipped += 1
                    continue

                if event.event_type == "job.execution_requested":
                    job_id = str(event.payload_json.get("job_id") or event.aggregate_id)
                    job = (
                        await session.execute(
                            select(ExecutionJobDB).where(ExecutionJobDB.id == job_id)
                        )
                    ).scalar_one_or_none()
                    if job is not None and job.state == JobState.CREATED.value:
                        job.state = validate_job_transition(JobState.CREATED, JobState.QUEUED).value

                self._dispatch_to_broker(event.event_type, dict(event.payload_json))
                event.status = "PUBLISHED"
                event.published_at = datetime.now(UTC)
                published += 1

            await session.commit()

        return RelayBatchSummary(fetched=len(events), published=published, skipped=skipped)
