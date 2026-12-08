"""Cấu hình ứng dụng Celery và hàng đợi phân tách cho Data Plane."""

from __future__ import annotations

from typing import Any

from celery import Celery

from uip_data_plane.config import DataPlaneSettings


def create_celery_app(settings: DataPlaneSettings | None = None) -> Celery:
    """Khởi tạo thực thể `Celery` với hai hàng đợi riêng (`pipeline_jobs`, `diagnostics`)."""
    cfg = settings or DataPlaneSettings.from_env()
    app = Celery("uip_data_plane", broker=cfg.redis_url)
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_always_eager=cfg.celery_always_eager,
        task_eager_propagates=True,
        task_default_queue="pipeline_jobs",
        task_routes={
            "uip.data_plane.execute_job": {"queue": "pipeline_jobs"},
            "uip.data_plane.run_diagnostic": {"queue": "diagnostics"},
        },
    )

    @app.task(name="uip.data_plane.execute_job")  # type: ignore[untyped-decorator]
    def execute_job_task(payload: dict[str, Any]) -> dict[str, Any]:
        """Task Celery tiếp nhận yêu cầu chạy Pipeline Job."""
        return {"dispatched": True, "kind": "pipeline_job", "payload": payload}

    @app.task(name="uip.data_plane.run_diagnostic")  # type: ignore[untyped-decorator]
    def run_diagnostic_task(payload: dict[str, Any]) -> dict[str, Any]:
        """Task Celery ưu tiên cao cho tác vụ chẩn đoán kết nối (`verify_connection`)."""
        return {"dispatched": True, "kind": "diagnostic", "payload": payload}

    return app
