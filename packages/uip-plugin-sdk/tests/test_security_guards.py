"""Kiểm thử các cơ chế bảo vệ chống Path Traversal và SSRF trong `uip-plugin-sdk`."""

from __future__ import annotations

from pathlib import Path

import pytest
from uip_core import ConnectorConfigError
from uip_plugin_sdk import validate_safe_path, validate_safe_url


def test_validate_safe_path_accepts_inside_and_blocks_traversal(tmp_path: Path) -> None:
    """Kiểm tra đường dẫn hợp lệ được phép và đường dẫn vượt thoát `base_dir` bị chặn."""
    safe_dir = tmp_path / "workspace"
    safe_dir.mkdir()
    target = safe_dir / "data.csv"
    target.write_text("id,name\n1,a\n", encoding="utf-8")

    resolved = validate_safe_path("data.csv", safe_dir)
    assert resolved == target.resolve()

    with pytest.raises(ConnectorConfigError) as exc_info:
        validate_safe_path("../../etc/passwd", safe_dir)
    assert exc_info.value.error_code == "PATH_TRAVERSAL_DENIED"

    with pytest.raises(ConnectorConfigError):
        validate_safe_path(str(tmp_path / "outside.csv"), safe_dir)


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://127.0.0.1:8000/api",
        "http://localhost:8080/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.12/internal",
        "http://172.16.5.4/metrics",
        "http://192.168.1.1/admin",
        "http://[::1]:8000/",
        "http://service.internal/v1",
        "ftp://example.com/file.csv",
    ],
)
def test_validate_safe_url_blocks_ssrf_targets(blocked_url: str) -> None:
    """Đảm bảo mọi địa chỉ loopback, link-local, RFC1918, metadata và non-HTTP bị chặn."""
    with pytest.raises(ConnectorConfigError) as exc_info:
        validate_safe_url(blocked_url)
    assert exc_info.value.error_code == "SSRF_URL_BLOCKED"


def test_validate_safe_url_allows_public_and_policy_override() -> None:
    """Cho phép URL công cộng hợp lệ và mạng nội bộ khi chính sách bật tường minh."""
    assert (
        validate_safe_url("https://api.example.com/v1/items") == "https://api.example.com/v1/items"
    )
    assert (
        validate_safe_url("http://10.0.0.5:8000/hook", allow_private_network=True)
        == "http://10.0.0.5:8000/hook"
    )
