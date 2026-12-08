"""Kiểm thử kiến trúc (Architecture Tests) bảo vệ ranh giới giữa Control Plane và Data Plane."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DP_DIR = ROOT_DIR / "services" / "data-plane"
DP_SRC = DP_DIR / "src" / "uip_data_plane"


def _extract_top_level_imports(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])
    return imported


def test_data_plane_never_imports_control_plane_or_fastapi() -> None:
    """Chứng minh `services/data-plane` không import `uip_control_plane` hay `fastapi`."""
    py_files = sorted(DP_SRC.rglob("*.py"))
    assert len(py_files) >= 6

    for py_file in py_files:
        roots = _extract_top_level_imports(py_file)
        forbidden = roots & {"uip_control_plane", "control_plane", "fastapi", "starlette"}
        assert not forbidden, (
            f"Tệp {py_file} trong data-plane không được import: {sorted(forbidden)}"
        )


def test_core_sdk_and_plugins_never_import_data_plane() -> None:
    """Chứng minh `uip-core`, `uip-plugin-sdk` và `plugins/*` không import Data Plane."""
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
            forbidden = roots & {"uip_data_plane", "data_plane", "celery", "redis", "docker"}
            assert not forbidden, f"Tệp {py_file} rò rỉ phụ thuộc Data Plane: {sorted(forbidden)}"


def test_data_plane_pyproject_does_not_depend_on_control_plane() -> None:
    """Kiểm tra `services/data-plane/pyproject.toml` không phụ thuộc `uip-control-plane`."""
    data = tomllib.loads((DP_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(data["project"]["dependencies"]).lower()
    assert "uip-control-plane" not in deps
    assert "fastapi" not in deps
