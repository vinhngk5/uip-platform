"""Kiểm thử kiến trúc (Architecture Tests) bảo vệ ranh giới cô lập của Engine Layer."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
ENGINE_OBSEI_DIR = ROOT_DIR / "packages" / "uip-engine-obsei"

FORBIDDEN_IN_CORE_AND_PLUGINS = frozenset({"obsei", "duckdb", "uip_engine_obsei"})
FORBIDDEN_IN_ENGINE_OBSEI = frozenset(
    {
        "fastapi",
        "starlette",
        "sqlalchemy",
        "alembic",
        "celery",
        "redis",
        "docker",
        "control_plane",
        "data_plane",
        "uip_control_plane",
        "uip_data_plane",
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


def test_core_sdk_and_plugins_never_import_obsei_or_engine_adapter() -> None:
    """Chứng minh `uip-core`, `uip-plugin-sdk` và `plugins/*` không phụ thuộc Obsei."""
    target_dirs = [
        ROOT_DIR / "packages" / "uip-core" / "src",
        ROOT_DIR / "packages" / "uip-plugin-sdk" / "src",
    ]
    for plugin_dir in sorted((ROOT_DIR / "plugins").iterdir()):
        src_dir = plugin_dir / "src"
        if src_dir.is_dir():
            target_dirs.append(src_dir)

    for src_dir in target_dirs:
        for py_file in sorted(src_dir.rglob("*.py")):
            roots = _extract_top_level_imports(py_file)
            forbidden = roots & FORBIDDEN_IN_CORE_AND_PLUGINS
            assert not forbidden, (
                f"Tệp {py_file} rò rỉ phụ thuộc vào engine/Obsei: {sorted(forbidden)}"
            )


def test_engine_obsei_never_imports_control_or_data_plane_infra() -> None:
    """Chứng minh `uip-engine-obsei` không import FastAPI, SQLAlchemy, Celery, Redis hay Docker."""
    src_dir = ENGINE_OBSEI_DIR / "src" / "uip_engine_obsei"
    py_files = sorted(src_dir.rglob("*.py"))
    assert len(py_files) >= 6

    for py_file in py_files:
        roots = _extract_top_level_imports(py_file)
        forbidden = roots & FORBIDDEN_IN_ENGINE_OBSEI
        assert not forbidden, (
            f"Tệp {py_file} trong uip-engine-obsei vi phạm ranh giới: {sorted(forbidden)}"
        )


def test_engine_obsei_pyproject_declares_core_and_obsei_only() -> None:
    """Kiểm tra `packages/uip-engine-obsei/pyproject.toml` chỉ phụ thuộc `uip-core` và `obsei`."""
    data = tomllib.loads((ENGINE_OBSEI_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    assert deps[0] == "uip-core"
    assert deps[1].startswith("obsei>=")
