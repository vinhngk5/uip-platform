"""SDK phát triển Plugin, Connector và kiểm thử hợp đồng cho UIP (`uip-plugin-sdk`)."""

from __future__ import annotations

from uip_plugin_sdk.base import (
    BaseSinkConnector,
    BaseSourceConnector,
    PluginPackage,
    parse_config_or_raise,
    validate_pydantic_config,
)
from uip_plugin_sdk.registry import (
    PLUGIN_ENTRY_POINT_GROUP,
    PluginDiscovery,
    PluginRegistry,
    compute_file_sha256,
    verify_artifact_sha256,
)
from uip_plugin_sdk.security import validate_safe_path, validate_safe_url
from uip_plugin_sdk.testing import (
    ConnectorContractTestSuite,
    SinkContractTestSuite,
    SourceContractTestSuite,
)

__version__ = "0.1.0"

__all__ = [
    "PLUGIN_ENTRY_POINT_GROUP",
    "BaseSinkConnector",
    "BaseSourceConnector",
    "ConnectorContractTestSuite",
    "PluginDiscovery",
    "PluginPackage",
    "PluginRegistry",
    "SinkContractTestSuite",
    "SourceContractTestSuite",
    "__version__",
    "compute_file_sha256",
    "parse_config_or_raise",
    "validate_pydantic_config",
    "validate_safe_path",
    "validate_safe_url",
    "verify_artifact_sha256",
]
