"""Kiểm thử kiến trúc (Architecture Tests) bảo vệ ranh giới Control Plane Modular Monolith."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
CP_DIR = ROOT_DIR / "services" / "control-plane"
CP_SRC = CP_DIR / "src" / "uip_control_plane"

FORBIDDEN_IN_CONTROL_PLANE = frozenset(
    {
        "obsei",
        "duckdb",
        "docker",
        "celery",
        "redis",
        "uip_engine_obsei",
        "uip_plugin_builtin_core",
        "uip_plugin_sdk",
        "data_plane",
        "uip_data_plane",
    }
)

FORBIDDEN_IN_API_LAYER = frozenset({"sqlalchemy"})


def _extract_imports(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module)
    return imported


def test_control_plane_never_imports_obsei_plugins_or_docker() -> None:
    """Chứng minh Control Plane không import Obsei, DuckDB, Docker, Celery hay mã Plugin."""
    py_files = sorted(CP_SRC.rglob("*.py"))
    assert len(py_files) >= 20

    for py_file in py_files:
        roots = {mod.split(".")[0] for mod in _extract_imports(py_file)}
        forbidden = roots & FORBIDDEN_IN_CONTROL_PLANE
        assert not forbidden, (
            f"Tệp {py_file} trong control-plane vi phạm ranh giới khi import: {sorted(forbidden)}"
        )


def test_control_plane_api_layer_never_touches_sqlalchemy_or_orm_models() -> None:
    """Chứng minh tầng `api/` chỉ gọi Application Services, không dùng ORM/SQLAlchemy trực tiếp."""
    api_files = sorted((CP_SRC / "api").rglob("*.py"))
    assert len(api_files) >= 15

    for py_file in api_files:
        full_imports = _extract_imports(py_file)
        roots = {mod.split(".")[0] for mod in full_imports}
        assert not (roots & FORBIDDEN_IN_API_LAYER), (
            f"Tệp API {py_file} không được import SQLAlchemy trực tiếp."
        )
        assert not any("orm_models" in mod for mod in full_imports), (
            f"Tệp API {py_file} không được import orm_models trực tiếp."
        )


def test_control_plane_pyproject_does_not_depend_on_obsei_or_docker() -> None:
    """Kiểm tra `services/control-plane/pyproject.toml` không khai báo obsei, docker hay celery."""
    data = tomllib.loads((CP_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(data["project"]["dependencies"]).lower()
    for forbidden in ("obsei", "duckdb", "docker", "celery", "redis", "uip-engine-obsei"):
        assert forbidden not in deps
