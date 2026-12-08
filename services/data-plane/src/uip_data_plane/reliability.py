"""Phân loại lỗi, tính toán độ trễ backoff + jitter và ngoại lệ Data Plane."""

from __future__ import annotations

import random
from enum import StrEnum

from uip_core import UIPCoreError


class FailureKind(StrEnum):
    """Phân loại lỗi để quyết định thử lại hay đẩy thẳng sang Dead-Letter."""

    TRANSIENT = "TRANSIENT"
    PERMANENT = "PERMANENT"


class RuntimeSecurityError(UIPCoreError):
    """Ngoại lệ khi vi phạm chính sách allowlist image/digest hoặc rò rỉ thông tin nhạy cảm."""

    default_error_code = "RUNTIME_SECURITY_VIOLATION"


class TenantQuotaExceededError(UIPCoreError):
    """Ngoại lệ khi Tenant đạt giới hạn số Job chạy đồng thời (`max_concurrent_jobs`)."""

    default_error_code = "TENANT_CONCURRENCY_QUOTA_EXCEEDED"


_PERMANENT_ERROR_CODES: frozenset[str] = frozenset(
    {
        "SSRF_URL_BLOCKED",
        "PATH_TRAVERSAL_DENIED",
        "PLUGIN_NOT_APPROVED",
        "INVALID_CONNECTOR_CONFIG",
        "ENGINE_CAPABILITY_MISMATCH",
        "SECRET_RESOLUTION_FAILED",
        "RUNTIME_IMAGE_NOT_APPROVED",
        "FORBIDDEN_RUNTIME_CREDENTIAL",
        "INVALID_SOURCE_CONNECTOR",
        "INVALID_SINK_CONNECTOR",
        "OBSEI_ENCRYPTION_UNAVAILABLE",
    }
)


def classify_failure(error_code: str | None, exc: BaseException | None = None) -> FailureKind:
    """Phân loại sự cố là lỗi tạm thời (`TRANSIENT`) hay lỗi vĩnh viễn (`PERMANENT`).

    Tham số:
        error_code: Mã lỗi Tiếng Anh IN HOA (nếu có).
        exc: Đối tượng ngoại lệ gốc phát sinh khi chạy tác vụ.

    Giá trị trả về:
        `FailureKind.PERMANENT` hoặc `FailureKind.TRANSIENT`.
    """
    if error_code and error_code in _PERMANENT_ERROR_CODES:
        return FailureKind.PERMANENT
    if isinstance(exc, RuntimeSecurityError):
        return FailureKind.PERMANENT
    if isinstance(exc, UIPCoreError) and exc.error_code in _PERMANENT_ERROR_CODES:
        return FailureKind.PERMANENT
    return FailureKind.TRANSIENT


def compute_backoff_delay(
    retry_attempt: int,
    *,
    base_delay_seconds: float = 2.0,
    max_delay_seconds: float = 60.0,
    jitter_ratio: float = 0.25,
    rng: random.Random | None = None,
) -> float:
    """Tính thời gian chờ thử lại theo hàm mũ (exponential backoff) cộng nhiễu ngẫu nhiên (jitter).

    Tham số:
        retry_attempt: Số thứ tự lần thử lại bắt đầu từ 0 (`0 -> base`, `1 -> 2*base`, ...).
        base_delay_seconds: Thời gian chờ cơ sở (giây).
        max_delay_seconds: Trần thời gian chờ tối đa (giây).
        jitter_ratio: Tỷ lệ nhiễu ngẫu nhiên trên mức trần backoff.
        rng: Bộ sinh số ngẫu nhiên tùy chọn để kiểm thử xác định.

    Giá trị trả về:
        Số giây cần chờ trước khi đưa tác vụ vào hàng đợi lại.
    """
    if retry_attempt < 0:
        retry_attempt = 0
    exponential = min(max_delay_seconds, base_delay_seconds * float(2**retry_attempt))
    generator = rng if rng is not None else random.SystemRandom()
    jitter = generator.uniform(0.0, exponential * jitter_ratio)
    return round(exponential + jitter, 3)
