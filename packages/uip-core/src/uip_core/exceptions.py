"""Hệ thống ngoại lệ chuẩn hóa của lõi UIP (error_code Tiếng Anh + message Tiếng Việt)."""

from __future__ import annotations

from typing import Any


class UIPCoreError(Exception):
    """Ngoại lệ cơ sở cho toàn bộ lỗi nghiệp vụ và hợp đồng trong `uip-core`.

    Mục đích:
        Chuẩn hóa cấu trúc phản hồi lỗi gồm mã máy đọc `error_code` (Tiếng Anh IN HOA)
        phục vụ SDK/tích hợp tự động và thông báo `message` (Tiếng Việt) dành cho người dùng.

    Tham số:
        message: Thông báo lỗi bằng Tiếng Việt mô tả nguyên nhân và hướng khắc phục.
        error_code: Mã lỗi máy đọc bằng Tiếng Anh IN HOA.
        details: Từ điển chứa ngữ cảnh bổ sung không nhạy cảm (tuyệt đối không chứa bí mật).
    """

    default_error_code: str = "UIP_CORE_ERROR"

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.error_code: str = error_code or self.default_error_code
        self.message: str = message
        self.details: dict[str, Any] = dict(details) if details is not None else {}
        super().__init__(f"[{self.error_code}] {self.message}")

    def to_dict(self) -> dict[str, Any]:
        """Chuyển đổi ngoại lệ thành từ điển chuẩn hóa phục vụ API và nhật ký kiểm toán.

        Giá trị trả về:
            Từ điển chứa `error_code`, `message` và `details`.
        """
        return {
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details,
        }


class ValidationError(UIPCoreError):
    """Ngoại lệ phát sinh khi dữ liệu hoặc cấu hình không vượt qua bước kiểm tra hợp lệ."""

    default_error_code = "UIP_VALIDATION_ERROR"


class InvalidStateTransitionError(UIPCoreError):
    """Ngoại lệ cơ sở khi thực hiện chuyển đổi trạng thái trái với máy trạng thái quy định."""

    default_error_code = "INVALID_STATE_TRANSITION"


class InvalidPluginTransitionError(InvalidStateTransitionError):
    """Ngoại lệ phát sinh khi chuyển trạng thái vòng đời Plugin không hợp lệ."""

    default_error_code = "INVALID_PLUGIN_STATE_TRANSITION"


class InvalidPipelineTransitionError(InvalidStateTransitionError):
    """Ngoại lệ phát sinh khi chuyển trạng thái vòng đời Pipeline không hợp lệ."""

    default_error_code = "INVALID_PIPELINE_STATE_TRANSITION"


class InvalidJobTransitionError(InvalidStateTransitionError):
    """Ngoại lệ phát sinh khi chuyển trạng thái vòng đời ExecutionJob không hợp lệ."""

    default_error_code = "INVALID_JOB_STATE_TRANSITION"


class PluginValidationError(ValidationError):
    """Ngoại lệ phát sinh khi `PluginManifest` sai cấu trúc hoặc không tương thích `api_version`."""

    default_error_code = "PLUGIN_VALIDATION_ERROR"


class PluginNotApprovedError(UIPCoreError):
    """Ngoại lệ phát sinh khi cố gắng sử dụng Plugin chưa được phê duyệt và kích hoạt."""

    default_error_code = "PLUGIN_NOT_APPROVED"


class IntegrityVerificationError(UIPCoreError):
    """Ngoại lệ phát sinh khi mã băm SHA-256 của artifact không khớp hoặc bị thiếu."""

    default_error_code = "ARTIFACT_INTEGRITY_ERROR"


class ConnectorConfigError(ValidationError):
    """Ngoại lệ phát sinh khi cấu hình của `SourceConnector` hoặc `SinkConnector` không hợp lệ."""

    default_error_code = "INVALID_CONNECTOR_CONFIG"


class ConnectionVerificationError(UIPCoreError):
    """Ngoại lệ phát sinh khi kiểm tra khả năng kết nối tới hệ thống nguồn/đích thất bại."""

    default_error_code = "CONNECTION_VERIFICATION_FAILED"


class EngineCapabilityMismatchError(UIPCoreError):
    """Ngoại lệ phát sinh khi ExecutionEngine không đáp ứng năng lực hoặc đầu nối của Pipeline."""

    default_error_code = "ENGINE_CAPABILITY_MISMATCH"


class EngineExecutionError(UIPCoreError):
    """Ngoại lệ phát sinh khi bộ máy thực thi gặp sự cố trong quá trình triển khai hoặc chạy job."""

    default_error_code = "ENGINE_EXECUTION_ERROR"


class SecretResolutionError(UIPCoreError):
    """Ngoại lệ phát sinh khi không thể phân giải `SecretReference` từ `SecretProvider`."""

    default_error_code = "SECRET_RESOLUTION_FAILED"


class TenantAccessDeniedError(UIPCoreError):
    """Ngoại lệ phát sinh khi chủ thể không có quyền truy cập tài nguyên thuộc Tenant/Workspace."""

    default_error_code = "TENANT_ACCESS_DENIED"
