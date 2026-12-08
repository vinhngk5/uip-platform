"""Máy trạng thái tường minh cho vòng đời Plugin, Pipeline và ExecutionJob."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import TypeVar

from uip_core.enums import JobState, PipelineState, PluginState
from uip_core.exceptions import (
    InvalidJobTransitionError,
    InvalidPipelineTransitionError,
    InvalidPluginTransitionError,
    InvalidStateTransitionError,
)

S = TypeVar("S", bound=StrEnum)

# Đồ thị chuyển đổi 8 trạng thái của PluginVersion (tách biệt INSTALLED và ENABLED)
PLUGIN_TRANSITIONS: Mapping[PluginState, frozenset[PluginState]] = {
    PluginState.DISCOVERED: frozenset({PluginState.VALIDATED, PluginState.REMOVED}),
    PluginState.VALIDATED: frozenset({PluginState.APPROVED, PluginState.REMOVED}),
    PluginState.APPROVED: frozenset({PluginState.INSTALLED, PluginState.REMOVED}),
    PluginState.INSTALLED: frozenset({PluginState.ENABLED, PluginState.DEPRECATED}),
    PluginState.ENABLED: frozenset({PluginState.DISABLED, PluginState.DEPRECATED}),
    PluginState.DISABLED: frozenset({PluginState.ENABLED, PluginState.DEPRECATED}),
    PluginState.DEPRECATED: frozenset({PluginState.REMOVED}),
    PluginState.REMOVED: frozenset(),
}

# Đồ thị chuyển đổi 6 trạng thái của PipelineDefinition
PIPELINE_TRANSITIONS: Mapping[PipelineState, frozenset[PipelineState]] = {
    PipelineState.DRAFT: frozenset({PipelineState.VALIDATED, PipelineState.RETIRED}),
    PipelineState.VALIDATED: frozenset({PipelineState.DEPLOYED, PipelineState.RETIRED}),
    PipelineState.DEPLOYED: frozenset({PipelineState.ACTIVE, PipelineState.RETIRED}),
    PipelineState.ACTIVE: frozenset({PipelineState.PAUSED, PipelineState.RETIRED}),
    PipelineState.PAUSED: frozenset({PipelineState.ACTIVE, PipelineState.RETIRED}),
    PipelineState.RETIRED: frozenset(),
}

# Đồ thị chuyển đổi 7 trạng thái của ExecutionJob
JOB_TRANSITIONS: Mapping[JobState, frozenset[JobState]] = {
    JobState.CREATED: frozenset({JobState.QUEUED, JobState.CANCELLED}),
    JobState.QUEUED: frozenset({JobState.RUNNING, JobState.CANCELLED}),
    JobState.RUNNING: frozenset(
        {JobState.SUCCEEDED, JobState.FAILED, JobState.RETRYING, JobState.CANCELLED}
    ),
    JobState.RETRYING: frozenset({JobState.QUEUED, JobState.FAILED, JobState.CANCELLED}),
    JobState.SUCCEEDED: frozenset(),
    JobState.FAILED: frozenset(),
    JobState.CANCELLED: frozenset(),
}


def _can_transition(transitions: Mapping[S, frozenset[S]], current: S, target: S) -> bool:
    """Kiểm tra một chuyển đổi trạng thái có nằm trong bảng chuyển đổi hợp lệ hay không."""
    return target in transitions.get(current, frozenset())


def _validate_transition(
    *,
    transitions: Mapping[S, frozenset[S]],
    current: S,
    target: S,
    entity_label: str,
    error_cls: type[InvalidStateTransitionError],
) -> S:
    """Xác thực chuyển đổi trạng thái dùng chung và ném ngoại lệ Tiếng Việt nếu trái phép."""
    if not _can_transition(transitions, current, target):
        allowed = sorted(state.value for state in transitions.get(current, frozenset()))
        allowed_text = ", ".join(allowed) if allowed else "không có trạng thái kế tiếp"
        raise error_cls(
            message=(
                f"Không thể chuyển trạng thái {entity_label} từ '{current.value}' "
                f"sang '{target.value}'. Các trạng thái hợp lệ tiếp theo: {allowed_text}."
            ),
            details={
                "entity": entity_label,
                "current_state": current.value,
                "target_state": target.value,
                "allowed_states": allowed,
            },
        )
    return target


def can_transition_plugin(current: PluginState, target: PluginState) -> bool:
    """Kiểm tra tính hợp lệ của chuyển đổi trạng thái Plugin mà không ném ngoại lệ.

    Tham số:
        current: Trạng thái hiện tại của `PluginVersion`.
        target: Trạng thái đích mong muốn.

    Giá trị trả về:
        `True` nếu chuyển đổi được phép, ngược lại là `False`.
    """
    return _can_transition(PLUGIN_TRANSITIONS, current, target)


def validate_plugin_transition(current: PluginState, target: PluginState) -> PluginState:
    """Xác thực chuyển đổi trạng thái vòng đời 8 bước của `PluginVersion`.

    Tham số:
        current: Trạng thái hiện tại của `PluginVersion`.
        target: Trạng thái đích cần chuyển sang.

    Giá trị trả về:
        Trạng thái đích `target` nếu hợp lệ.

    Ngoại lệ:
        InvalidPluginTransitionError: Khi chuyển đổi vi phạm đồ thị vòng đời Plugin.
    """
    return _validate_transition(
        transitions=PLUGIN_TRANSITIONS,
        current=current,
        target=target,
        entity_label="Plugin",
        error_cls=InvalidPluginTransitionError,
    )


def can_transition_pipeline(current: PipelineState, target: PipelineState) -> bool:
    """Kiểm tra tính hợp lệ của chuyển đổi trạng thái Pipeline mà không ném ngoại lệ."""
    return _can_transition(PIPELINE_TRANSITIONS, current, target)


def validate_pipeline_transition(current: PipelineState, target: PipelineState) -> PipelineState:
    """Xác thực chuyển đổi trạng thái vòng đời 6 bước của `PipelineDefinition`.

    Tham số:
        current: Trạng thái hiện tại của `PipelineDefinition`.
        target: Trạng thái đích cần chuyển sang.

    Giá trị trả về:
        Trạng thái đích `target` nếu hợp lệ.

    Ngoại lệ:
        InvalidPipelineTransitionError: Khi chuyển đổi vi phạm đồ thị vòng đời Pipeline.
    """
    return _validate_transition(
        transitions=PIPELINE_TRANSITIONS,
        current=current,
        target=target,
        entity_label="Pipeline",
        error_cls=InvalidPipelineTransitionError,
    )


def can_transition_job(current: JobState, target: JobState) -> bool:
    """Kiểm tra tính hợp lệ của chuyển đổi trạng thái ExecutionJob mà không ném ngoại lệ."""
    return _can_transition(JOB_TRANSITIONS, current, target)


def validate_job_transition(current: JobState, target: JobState) -> JobState:
    """Xác thực chuyển đổi trạng thái vòng đời 7 bước của `ExecutionJob`.

    Tham số:
        current: Trạng thái hiện tại của `ExecutionJob`.
        target: Trạng thái đích cần chuyển sang.

    Giá trị trả về:
        Trạng thái đích `target` nếu hợp lệ.

    Ngoại lệ:
        InvalidJobTransitionError: Khi chuyển đổi vi phạm đồ thị vòng đời Job.
    """
    return _validate_transition(
        transitions=JOB_TRANSITIONS,
        current=current,
        target=target,
        entity_label="ExecutionJob",
        error_cls=InvalidJobTransitionError,
    )


def is_plugin_executable(state: PluginState) -> bool:
    """Kiểm tra trạng thái của phiên bản Plugin có được phép thực thi trong Data Plane không.

    Lưu ý:
        Chỉ trạng thái `PluginState.ENABLED` mới được phép thực thi; các trạng thái
        như `APPROVED` hoặc `INSTALLED` chưa kích hoạt đều trả về `False`.
    """
    return state == PluginState.ENABLED
