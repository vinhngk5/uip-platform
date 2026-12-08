"""Kiểm thử máy trạng thái cho Plugin (8 bước), Pipeline (6 bước) và Job (7 bước)."""

from __future__ import annotations

import pytest
from uip_core import (
    ConnectorCapability,
    ConnectorDirection,
    ConnectorInstance,
    ExecutionJob,
    InvalidJobTransitionError,
    InvalidPipelineTransitionError,
    InvalidPluginTransitionError,
    JobState,
    PipelineDefinition,
    PipelineState,
    PluginDocumentation,
    PluginManifest,
    PluginState,
    PluginVersion,
    can_transition_job,
    can_transition_pipeline,
    can_transition_plugin,
    is_plugin_executable,
)
from uip_core.manifest import ConnectorDefinitionSpec


def _sample_plugin_version() -> PluginVersion:
    """Khởi tạo một `PluginVersion` ở trạng thái `DISCOVERED`."""
    manifest = PluginManifest(
        plugin_id="uip.sample",
        name="Plugin mẫu",
        version="1.0.0",
        api_version="1.0.0",
        description="Plugin phục vụ test vòng đời.",
        author="UIP",
        entry_point="uip_sample:register",
        connector_definitions=[
            ConnectorDefinitionSpec(
                connector_id="sample-source",
                name="Nguồn mẫu",
                version="1.0.0",
                direction=ConnectorDirection.SOURCE,
                capabilities=[ConnectorCapability.BATCH_READ],
                supported_engines=["mock"],
            )
        ],
        supported_engines=["mock"],
        documentation=PluginDocumentation(summary="Tài liệu mẫu."),
    )
    return PluginVersion(
        plugin_id=manifest.plugin_id,
        version="1.0.0",
        manifest=manifest,
        artifact_uri="s3://uip/sample.whl",
        artifact_sha256="d" * 64,
    )


def test_plugin_8_state_lifecycle_happy_path_and_disable_reenable() -> None:
    """Kiểm tra đầy đủ vòng đời 8 trạng thái tách biệt `INSTALLED` và `ENABLED`."""
    pv = _sample_plugin_version()
    assert pv.state == PluginState.DISCOVERED
    assert not is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.VALIDATED)
    pv = pv.transition_to(PluginState.APPROVED, actor_id="admin_01")
    assert pv.approved_by == "admin_01"
    assert pv.approved_at is not None
    assert not is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.INSTALLED)
    assert not is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.ENABLED)
    assert is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.DISABLED)
    assert not is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.ENABLED)
    assert is_plugin_executable(pv.state)

    pv = pv.transition_to(PluginState.DEPRECATED)
    pv = pv.transition_to(PluginState.REMOVED)
    assert pv.state == PluginState.REMOVED


def test_plugin_cannot_skip_approval_or_install() -> None:
    """Đảm bảo không thể nhảy cóc từ `DISCOVERED` hoặc `VALIDATED` sang `ENABLED`."""
    assert not can_transition_plugin(PluginState.DISCOVERED, PluginState.ENABLED)
    pv = _sample_plugin_version().transition_to(PluginState.VALIDATED)

    with pytest.raises(InvalidPluginTransitionError) as exc_info:
        pv.transition_to(PluginState.ENABLED)

    assert exc_info.value.error_code == "INVALID_PLUGIN_STATE_TRANSITION"
    assert "Không thể chuyển trạng thái Plugin" in exc_info.value.message


def test_pipeline_6_state_lifecycle_and_invalid_transitions() -> None:
    """Kiểm tra vòng đời 6 trạng thái của `PipelineDefinition`."""
    source_inst = ConnectorInstance(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        connector_definition_id="cdf_1",
        name="Nguồn CSV",
        direction=ConnectorDirection.SOURCE,
    )
    pipe = PipelineDefinition(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        name="Pipeline chuẩn",
        inputs=[source_inst],
    )
    assert pipe.state == PipelineState.DRAFT

    pipe = (
        pipe.transition_to(PipelineState.VALIDATED)
        .transition_to(PipelineState.DEPLOYED)
        .transition_to(PipelineState.ACTIVE)
        .transition_to(PipelineState.PAUSED)
        .transition_to(PipelineState.ACTIVE)
        .transition_to(PipelineState.RETIRED)
    )
    assert pipe.state == PipelineState.RETIRED
    assert not can_transition_pipeline(PipelineState.RETIRED, PipelineState.ACTIVE)

    with pytest.raises(InvalidPipelineTransitionError) as exc_info:
        pipe.transition_to(PipelineState.ACTIVE)
    assert exc_info.value.error_code == "INVALID_PIPELINE_STATE_TRANSITION"


def test_job_7_state_lifecycle_retry_and_invalid_transitions() -> None:
    """Kiểm tra vòng đời 7 trạng thái của `ExecutionJob` gồm retry và terminal states."""
    job = ExecutionJob(
        tenant_id="tnt_1",
        workspace_id="wsp_1",
        pipeline_id="pip_1",
        pipeline_version=2,
        engine_type="obsei",
        idempotency_key="idem-job-1",
    )
    assert job.state == JobState.CREATED

    job = job.transition_to(JobState.QUEUED).transition_to(JobState.RUNNING)
    assert job.started_at is not None

    job = job.transition_to(
        JobState.RETRYING,
        error_code="TRANSIENT_TIMEOUT",
        error_message="Hết thời gian chờ kết nối tạm thời.",
    )
    assert job.retry_count == 1
    assert job.error_code == "TRANSIENT_TIMEOUT"

    job = job.transition_to(JobState.QUEUED).transition_to(JobState.RUNNING)
    job = job.transition_to(JobState.SUCCEEDED)
    assert job.finished_at is not None
    assert not can_transition_job(JobState.SUCCEEDED, JobState.RUNNING)

    with pytest.raises(InvalidJobTransitionError) as exc_info:
        job.transition_to(JobState.FAILED)
    assert exc_info.value.error_code == "INVALID_JOB_STATE_TRANSITION"
