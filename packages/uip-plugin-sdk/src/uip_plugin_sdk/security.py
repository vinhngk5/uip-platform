"""Các hàm kiểm tra an toàn dùng chung cho Plugin & Connector (SSRF & Path Traversal)."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from urllib.parse import urlsplit

from uip_core import ConnectorConfigError

_INTERNAL_HOST_SUFFIXES = (".localhost", ".local", ".internal")
_ALLOWED_SCHEMES = frozenset({"http", "https"})


def validate_safe_path(file_path: str | Path, base_dir: str | Path) -> Path:
    """Xác thực đường dẫn tệp nằm an toàn trong thư mục gốc `base_dir` (chống Path Traversal).

    Mục đích:
        Ngăn chặn lỗ hổng leo thang thư mục (`../`, symlink thoát ra ngoài phạm vi workspace)
        khi các đầu nối tệp (CSV, JSON, JSONL, SQLite) đọc hoặc ghi tệp cục bộ.

    Tham số:
        file_path: Đường dẫn tương đối hoặc tuyệt đối cần kiểm tra.
        base_dir: Thư mục gốc hợp lệ của workspace/runtime được phép truy cập.

    Giá trị trả về:
        Đối tượng `Path` đã được chuẩn hóa (`resolve()`) nằm trong `base_dir`.

    Ngoại lệ:
        ConnectorConfigError: Phát sinh khi đường dẫn chứa ký tự NUL hoặc vượt thoát `base_dir`.
    """
    raw_str = str(file_path)
    if "\x00" in raw_str or not raw_str.strip():
        raise ConnectorConfigError(
            message="Đường dẫn tệp không hợp lệ hoặc bị rỗng.",
            error_code="PATH_TRAVERSAL_DENIED",
            details={"path": raw_str},
        )

    base = Path(base_dir).resolve()
    candidate = Path(raw_str)
    resolved = (base / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()

    if not resolved.is_relative_to(base):
        raise ConnectorConfigError(
            message=(
                f"Đường dẫn '{raw_str}' vượt ra ngoài phạm vi thư mục cho phép '{base}'. "
                "Thao tác bị chặn để chống Path Traversal."
            ),
            error_code="PATH_TRAVERSAL_DENIED",
            details={"path": raw_str, "base_dir": str(base)},
        )
    return resolved


def _is_forbidden_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Kiểm tra địa chỉ IP có thuộc dải nội bộ, loopback, link-local hay không."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_safe_url(url: str, *, allow_private_network: bool = False) -> str:
    """Kiểm tra URL hợp lệ và chặn nguy cơ SSRF tới địa chỉ nội bộ/metadata cloud.

    Mục đích:
        Chặn các URL trỏ tới loopback (`127.0.0.0/8`, `::1`), link-local (`169.254.0.0/16`),
        dải mạng riêng RFC1918 và tên miền nội bộ (`localhost`, `*.local`, `*.internal`)
        trừ khi được quản trị viên cho phép qua chính sách (`allow_private_network=True`).

    Tham số:
        url: Chuỗi URL cần kiểm tra.
        allow_private_network: Cho phép truy cập mạng nội bộ khi chính sách tenant phê duyệt.

    Giá trị trả về:
        Chuỗi URL hợp lệ nếu vượt qua kiểm tra.

    Ngoại lệ:
        ConnectorConfigError: Khi URL sai giao thức hoặc trỏ tới địa chỉ bị chặn SSRF.
    """
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise ConnectorConfigError(
            message=f"URL '{url}' chỉ được phép sử dụng giao thức HTTP hoặc HTTPS.",
            error_code="SSRF_URL_BLOCKED",
            details={"url": url, "scheme": scheme},
        )

    host = (parsed.hostname or "").strip().rstrip(".").lower()
    if not host:
        raise ConnectorConfigError(
            message=f"URL '{url}' không chứa tên máy chủ (hostname) hợp lệ.",
            error_code="SSRF_URL_BLOCKED",
            details={"url": url},
        )

    if allow_private_network:
        return cleaned

    if host == "localhost" or host.endswith(_INTERNAL_HOST_SUFFIXES) or "." not in host:
        try:
            # Nếu host là địa chỉ IP dạng số (ví dụ IPv6 rút gọn) thì kiểm tra ở bước IP phía dưới
            ipaddress.ip_address(host.strip("[]"))
        except ValueError:
            raise ConnectorConfigError(
                message=(
                    f"URL '{url}' trỏ tới tên máy chủ nội bộ '{host}' đã bị chặn để chống SSRF."
                ),
                error_code="SSRF_URL_BLOCKED",
                details={"url": url, "host": host},
            ) from None

    try:
        ip_obj = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return cleaned

    if _is_forbidden_ip(ip_obj):
        raise ConnectorConfigError(
            message=(
                f"URL '{url}' trỏ tới địa chỉ IP nội bộ/loopback/link-local '{ip_obj}' "
                "đã bị chặn để chống SSRF."
            ),
            error_code="SSRF_URL_BLOCKED",
            details={"url": url, "ip": str(ip_obj)},
        )
    return cleaned
