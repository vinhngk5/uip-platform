"""Kiểm thử kiến trúc (Architecture Tests) bảo vệ ranh giới cô lập Plugin & Plugin SDK."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
PLUGIN_SDK_DIR = ROOT_DIR / "packages" / "uip-plugin-sdk"
PLUGINS_ROOT = ROOT_DIR / "plugins"

FORBIDDEN_PLUGIN_IMPORTS = frozenset(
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
        "control_plane",
        "data_plane",
        "uip_control_plane",
        "uip_data_plane",
        "uip_engine_obsei",
    }
)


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


def test_plugin_sdk_and_plugins_respect_dependency_boundaries() -> None:
    """Chứng minh `uip-plugin-sdk` và `plugins/*` không import Control/Data Plane hay Obsei."""
    target_dirs = [PLUGIN_SDK_DIR / "src"]
    for plugin_dir in sorted(PLUGINS_ROOT.iterdir()):
        src_dir = plugin_dir / "src"
        if src_dir.is_dir():
            target_dirs.append(src_dir)

    checked_files = 0
    for src_dir in target_dirs:
        for py_file in sorted(src_dir.rglob("*.py")):
            checked_files += 1
            roots = _extract_top_level_imports(py_file)
            forbidden = roots & FORBIDDEN_PLUGIN_IMPORTS
            assert not forbidden, (
                f"Tệp {py_file} vi phạm ranh giới cô lập plugin khi import: {sorted(forbidden)}"
            )

    assert checked_files >= 10, "Phải quét được mã nguồn trong uip-plugin-sdk và plugins/*."


def test_plugin_sdk_depends_only_on_uip_core() -> None:
    """Kiểm tra `packages/uip-plugin-sdk/pyproject.toml` chỉ phụ thuộc `uip-core`."""
    data = tomllib.loads((PLUGIN_SDK_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert deps == ["uip-core"], f"Phụ thuộc không hợp lệ trong uip-plugin-sdk: {deps}"
