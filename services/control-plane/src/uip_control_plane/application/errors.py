"""Ngoại lệ tầng ứng dụng của Control Plane (`error_code` Tiếng Anh + `message` Tiếng Việt)."""

from __future__ import annotations

from uip_core import UIPCoreError


class ResourceNotFoundError(UIPCoreError):
    """Ngoại lệ khi không tìm thấy tài nguyên trong phạm vi Tenant hiện tại."""

    default_error_code = "RESOURCE_NOT_FOUND"


class ConflictError(UIPCoreError):
    """Ngoại lệ khi tài nguyên hoặc trạng thái bị xung đột/trùng lặp."""

    default_error_code = "RESOURCE_CONFLICT"


class ForbiddenActionError(UIPCoreError):
    """Ngoại lệ khi chủ thể không đủ quyền RBAC để thực hiện hành động."""

    default_error_code = "PERMISSION_DENIED"
