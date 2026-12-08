"""Gói plugin khởi đầu chứa 7 đầu nối chuẩn của UIP (`uip-plugin-builtin-core`)."""

from __future__ import annotations

from uip_plugin_builtin_core.plugin import PLUGIN_MANIFEST, register_plugin

__version__ = "0.1.0"

__all__ = ["PLUGIN_MANIFEST", "__version__", "register_plugin"]
