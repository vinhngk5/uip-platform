"""Kiểm thử đăng ký entry point và tích hợp end-to-end của `uip-plugin-builtin-core`."""

from __future__ import annotations

import json
from pathlib import Path

from uip_core import PluginState
from uip_plugin_sdk import PluginDiscovery, PluginRegistry


def test_builtin_plugin_discovered_via_real_entry_points() -> None:
    """Xác nhận entry point `uip.plugins` trong môi trường đã cài đặt khám phá đúng gói."""
    discovery = PluginDiscovery()
    packages = discovery.discover_packages(allow_names={"builtin-core"})
    assert len(packages) == 1

    pkg = packages[0]
    assert pkg.manifest.plugin_id == "uip.builtin.core"
    assert len(pkg.manifest.connector_definitions) == 7
    assert pkg.missing_connector_factories() == []


def test_builtin_plugin_full_lifecycle_and_csv_to_jsonl_flow(tmp_path: Path) -> None:
    """Chạy luồng thực tế CSV Source -> JSONL Sink thông qua `PluginRegistry`."""
    pkg = PluginDiscovery().discover_packages(allow_names={"builtin-core"})[0]
    registry = PluginRegistry()
    pv = registry.register_package(
        pkg,
        artifact_uri="s3://uip-wheels/uip_plugin_builtin_core-0.1.0-py3-none-any.whl",
        artifact_sha256="a" * 64,
    )
    registry.validate_version(pv.plugin_id, pv.version)
    registry.approve_version(pv.plugin_id, pv.version, actor_id="admin_01")
    registry.install_version(pv.plugin_id, pv.version)
    pv = registry.enable_version(pv.plugin_id, pv.version)
    assert pv.state == PluginState.ENABLED

    csv_file = tmp_path / "feedback.csv"
    csv_file.write_text("id,text,rating\n1,Tuyệt vời,5\n2,Cần cải thiện,3\n", encoding="utf-8")

    csv_def = registry.find_definition_by_connector_id("csv-source")
    jsonl_def = registry.find_definition_by_connector_id("jsonl-sink")

    source = registry.instantiate_source(csv_def.id)
    sink = registry.instantiate_sink(jsonl_def.id)

    read_res = source.read(
        {"base_dir": str(tmp_path), "file_path": "feedback.csv", "id_column": "id"},
        limit=10,
    )
    assert len(read_res.records) == 2

    out_cfg = {"base_dir": str(tmp_path), "file_path": "out/result.jsonl"}
    write_res = sink.write(out_cfg, read_res.records, idempotency_key="flow-1")
    assert write_res.written_count == 2

    lines = (tmp_path / "out/result.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["payload"]["text"] == "Tuyệt vời"
