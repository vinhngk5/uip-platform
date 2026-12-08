"""Kiểm thử kiến trúc (Architecture Tests) bảo vệ ranh giới độc lập của `uip-core`."""

from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
UIP_CORE_DIR = ROOT_DIR / "packages" / "uip-core"
UIP_CORE_SRC = UIP_CORE_DIR / "src" / "uip_core"

FORBIDDEN_IMPORTS = frozenset(
    {
        "fastapi",
        "starlette",
        "sqlalchemy",
        "alembic",
        "celery",
        "redis",
        "docker",
        "obsei",
        "duckdb",
        "httpx",
        "requests",
        "control_plane",
        "data_plane",
        "uip_control_plane",
        "uip_data_plane",
        "uip_engine_obsei",
        "uip_plugin_sdk",
        "uip_sdk",
    }
)

ALLOWED_THIRD_PARTY_ROOTS = frozenset({"pydantic", "uip_core"})


def _extract_top_level_imports(py_file: Path) -> set[str]:
    """Phân tích AST của tệp Python và trích xuất tên các module gốc được import."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])
    return imported


def test_uip_core_has_no_forbidden_imports() -> None:
    """Chứng minh `uip-core` chỉ dùng Python stdlib và `pydantic`, không rò rỉ framework/engine."""
    py_files = sorted(UIP_CORE_SRC.rglob("*.py"))
    assert py_files, "Phải tìm thấy mã nguồn Python trong packages/uip-core/src/uip_core."

    stdlib_roots = sys.stdlib_module_names | {"__future__"}

    for py_file in py_files:
        roots = _extract_top_level_imports(py_file)
        forbidden_found = roots & FORBIDDEN_IMPORTS
        assert not forbidden_found, (
            f"Tệp {py_file} vi phạm ranh giới kiến trúc khi import: {sorted(forbidden_found)}"
        )

        unknown_roots = roots - stdlib_roots - ALLOWED_THIRD_PARTY_ROOTS
        assert not unknown_roots, (
            f"Tệp {py_file} import thư viện ngoài không nằm trong danh sách cho phép "
            f"(chỉ stdlib + pydantic): {sorted(unknown_roots)}"
        )


def test_uip_core_pyproject_declares_only_pydantic() -> None:
    """Kiểm tra `packages/uip-core/pyproject.toml` chỉ khai báo duy nhất `pydantic>=2.0`."""
    data = tomllib.loads((UIP_CORE_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert isinstance(deps, list)
    assert len(deps) == 1
    assert deps[0].startswith("pydantic>="), f"Phụ thuộc không hợp lệ trong uip-core: {deps}"
