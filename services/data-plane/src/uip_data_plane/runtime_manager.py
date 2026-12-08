"""Quản lý thực thi Runtime cô lập (`RuntimeManager`) với Docker Allowlist & Hardening."""

from __future__ import annotations

import contextlib
import re
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

import docker
from pydantic import BaseModel, ConfigDict, Field
from uip_core import Runtime, RuntimeContext

from uip_data_plane.reliability import RuntimeSecurityError

_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_FORBIDDEN_ENV_KEYS = frozenset(
    {
        "UIP_DATABASE_URL",
        "DATABASE_URL",
        "POSTGRES_PASSWORD",
        "POSTGRES_USER",
        "PGPASSWORD",
        "CONTROL_PLANE_DB_URL",
    }
)
_FORBIDDEN_ENV_PREFIXES = ("CONTROL_PLANE_DB_", "PG_")
_FORBIDDEN_DSN_SUBSTRINGS = ("postgresql://", "postgresql+asyncpg://", "postgresql+psycopg://")


class RuntimeContainerSpec(BaseModel):
    """Đặc tả container đã qua hardening trước khi gửi xuống Docker Daemon."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    image_ref: str = Field(min_length=1)
    command: list[str] = Field(min_length=1)
    user: str = "10001:10001"
    read_only: bool = True
    nano_cpus: int = Field(ge=1)
    mem_limit: str = Field(min_length=2)
    network_mode: str = "none"
    cap_drop: list[str] = Field(default_factory=lambda: ["ALL"])
    security_opt: list[str] = Field(default_factory=lambda: ["no-new-privileges:true"])
    binds: dict[str, dict[str, str]] = Field(default_factory=dict)
    tmpfs: dict[str, str] = Field(default_factory=lambda: {"/tmp": "rw,noexec,nosuid,size=64m"})
    environment: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=300, ge=1)


class RuntimeExecutionResult(BaseModel):
    """Kết quả thu thập từ một phiên chạy container Runtime cô lập."""

    model_config = ConfigDict(extra="forbid")

    exit_code: int
    logs: str = ""
    timed_out: bool = False
    error_code: str | None = None
    error_message: str | None = None


@runtime_checkable
class RuntimeBackend(Protocol):
    """Hợp đồng trừu tượng phía sau `RuntimeManager` (Docker hôm nay, K8s tương lai)."""

    def run_container(self, spec: RuntimeContainerSpec) -> RuntimeExecutionResult:
        """Khởi chạy container theo `spec`, chờ kết thúc/timeout, thu logs và dọn container."""
        ...


class DockerRuntimeBackend:
    """Adapter gọi Docker Engine qua `docker` SDK cho `RuntimeManager`."""

    def __init__(self, client: docker.DockerClient | None = None) -> None:
        self._client = client

    def _get_client(self) -> docker.DockerClient:
        if self._client is None:
            self._client = docker.from_env()
        return self._client

    def run_container(self, spec: RuntimeContainerSpec) -> RuntimeExecutionResult:
        """Khởi chạy container non-root với giới hạn tài nguyên và thu thập logs."""
        client = self._get_client()
        container = client.containers.run(
            image=spec.image_ref,
            command=spec.command,
            detach=True,
            user=spec.user,
            read_only=spec.read_only,
            nano_cpus=spec.nano_cpus,
            mem_limit=spec.mem_limit,
            network_mode=spec.network_mode,
            cap_drop=spec.cap_drop,
            security_opt=spec.security_opt,
            volumes=spec.binds,
            tmpfs=spec.tmpfs,
            environment=spec.environment,
        )
        timed_out = False
        exit_code = -1
        try:
            wait_res = container.wait(timeout=spec.timeout_seconds)
            exit_code = int(wait_res.get("StatusCode", -1))
        except Exception as exc:
            timed_out = "timeout" in str(exc).lower() or isinstance(exc, TimeoutError)
            with contextlib.suppress(Exception):
                container.stop(timeout=5)
            if timed_out:
                logs_bytes = container.logs(tail=200)
                logs = (
                    logs_bytes.decode("utf-8", errors="replace")
                    if isinstance(logs_bytes, bytes)
                    else str(logs_bytes)
                )
                return RuntimeExecutionResult(
                    exit_code=124,
                    logs=logs,
                    timed_out=True,
                    error_code="RUNTIME_EXECUTION_TIMEOUT",
                    error_message="Phiên chạy Runtime vượt quá thời gian cho phép và đã bị dừng.",
                )
            return RuntimeExecutionResult(
                exit_code=-1,
                error_code="RUNTIME_CONTAINER_ERROR",
                error_message=f"Container Runtime gặp lỗi trong khi chờ kết quả: {exc}",
            )
        finally:
            try:
                logs_raw = container.logs(tail=500)
                collected_logs = (
                    logs_raw.decode("utf-8", errors="replace")
                    if isinstance(logs_raw, bytes)
                    else str(logs_raw)
                )
            except Exception:
                collected_logs = ""
            with contextlib.suppress(Exception):
                container.remove(force=True)

        if exit_code != 0:
            return RuntimeExecutionResult(
                exit_code=exit_code,
                logs=collected_logs,
                timed_out=False,
                error_code="RUNTIME_NON_ZERO_EXIT",
                error_message=f"Container Runtime thoát với mã lỗi {exit_code}.",
            )
        return RuntimeExecutionResult(exit_code=0, logs=collected_logs, timed_out=False)


class RuntimeManager:
    """Bộ điều phối Runtime cô lập bảo vệ allowlist image/digest và ngăn rò rỉ DB Control Plane.

    Mục đích:
        Chỉ cho phép chạy các image nằm trong danh sách đã phê duyệt (`is_approved=True`,
        khớp SHA-256 digest), áp dụng container hardening (non-root, read-only, giới hạn CPU/RAM,
        không mount docker.sock), chặn tuyệt đối thông tin đăng nhập PostgreSQL của Control Plane,
        và cấp phát thư mục dữ liệu/DuckDB riêng cho từng phiên thực thi.
    """

    def __init__(
        self,
        *,
        backend: RuntimeBackend | None = None,
        approved_digests: set[str] | None = None,
        network_mode: str = "none",
    ) -> None:
        self._backend: RuntimeBackend = backend or DockerRuntimeBackend()
        self._approved_digests = approved_digests
        if network_mode == "host":
            raise RuntimeSecurityError(
                message="Tuyệt đối không cho phép cấu hình network_mode='host' cho Runtime.",
                error_code="FORBIDDEN_RUNTIME_NETWORK",
            )
        self._network_mode = network_mode

    def validate_runtime_image(self, runtime: Runtime) -> str:
        """Kiểm tra `Runtime` đã được phê duyệt và khớp allowlist image/SHA-256 digest."""
        if not runtime.is_approved:
            raise RuntimeSecurityError(
                message=(
                    f"Runtime '{runtime.image_repository}:{runtime.image_tag}' chưa được "
                    "Platform Admin phê duyệt."
                ),
                error_code="RUNTIME_IMAGE_NOT_APPROVED",
                details={"runtime_id": runtime.id},
            )
        if _DIGEST_RE.fullmatch(runtime.image_digest) is None:
            raise RuntimeSecurityError(
                message=f"Digest của Runtime '{runtime.id}' không đúng định dạng sha256.",
                error_code="RUNTIME_IMAGE_NOT_APPROVED",
            )
        if (
            self._approved_digests is not None
            and runtime.image_digest not in self._approved_digests
        ):
            raise RuntimeSecurityError(
                message=(
                    f"Digest '{runtime.image_digest}' không nằm trong allowlist của RuntimeManager."
                ),
                error_code="RUNTIME_IMAGE_NOT_APPROVED",
                details={"image_digest": runtime.image_digest},
            )
        return f"{runtime.image_repository}@{runtime.image_digest}"

    def validate_environment_isolation(self, environment: dict[str, str]) -> None:
        """Chặn tuyệt đối mọi biến môi trường chứa credentials PostgreSQL của Control Plane."""
        for key, value in environment.items():
            upper_key = key.upper()
            if upper_key in _FORBIDDEN_ENV_KEYS or upper_key.startswith(_FORBIDDEN_ENV_PREFIXES):
                raise RuntimeSecurityError(
                    message=(
                        f"Phát hiện biến môi trường bị cấm '{key}' trong ngữ cảnh Runtime. "
                        "Container Runtime không được giữ thông tin đăng nhập DB Control Plane."
                    ),
                    error_code="FORBIDDEN_RUNTIME_CREDENTIAL",
                    details={"env_key": key},
                )
            lower_val = value.lower()
            if any(dsn in lower_val for dsn in _FORBIDDEN_DSN_SUBSTRINGS):
                raise RuntimeSecurityError(
                    message=(
                        f"Giá trị biến môi trường '{key}' chứa chuỗi kết nối PostgreSQL bị cấm."
                    ),
                    error_code="FORBIDDEN_RUNTIME_CREDENTIAL",
                    details={"env_key": key},
                )

    def build_container_spec(
        self,
        *,
        runtime: Runtime,
        runtime_context: RuntimeContext,
        command: Sequence[str],
    ) -> RuntimeContainerSpec:
        """Tạo `RuntimeContainerSpec` đã kiểm tra allowlist và áp dụng toàn bộ hardening."""
        if isinstance(command, str) or not command:
            raise RuntimeSecurityError(
                message="Lệnh thực thi Runtime phải là danh sách tham số (argv list) an toàn.",
                error_code="INVALID_RUNTIME_COMMAND",
            )
        image_ref = self.validate_runtime_image(runtime)
        env = dict(runtime_context.environment)
        self.validate_environment_isolation(env)

        exec_dir = Path(runtime_context.execution_dir).resolve()
        exec_dir.mkdir(parents=True, exist_ok=True)

        # Gắn mặc định OBSEI_EGRESS_MODE=air_gapped nếu chưa được cấu hình tường minh
        env.setdefault("OBSEI_EGRESS_MODE", "air_gapped")
        env["UIP_RUNTIME_DATA_DIR"] = "/var/lib/uip/runtime"

        return RuntimeContainerSpec(
            image_ref=image_ref,
            command=list(command),
            user="10001:10001",
            read_only=True,
            nano_cpus=int(runtime.cpu_limit * 1_000_000_000),
            mem_limit=f"{runtime.memory_limit_mb}m",
            network_mode=self._network_mode,
            binds={
                str(exec_dir): {
                    "bind": "/var/lib/uip/runtime",
                    "mode": "rw",
                }
            },
            environment=env,
            timeout_seconds=runtime_context.timeout_seconds,
        )

    def execute(
        self,
        *,
        runtime: Runtime,
        runtime_context: RuntimeContext,
        command: Sequence[str],
        cleanup_after: bool = False,
    ) -> RuntimeExecutionResult:
        """Khởi chạy Runtime container cô lập và tùy chọn dọn thư mục tạm sau khi xong."""
        spec = self.build_container_spec(
            runtime=runtime,
            runtime_context=runtime_context,
            command=command,
        )
        try:
            return self._backend.run_container(spec)
        finally:
            if cleanup_after:
                self.cleanup_execution_dir(runtime_context.execution_dir)

    @staticmethod
    def cleanup_execution_dir(execution_dir: str | Path) -> None:
        """Dọn dẹp thư mục dữ liệu tạm/DuckDB sau khi phiên thực thi kết thúc."""
        target = Path(execution_dir)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
