"""Điểm vào đăng ký `PluginManifest` và 7 đầu nối của `uip-plugin-builtin-core`."""

from __future__ import annotations

from uip_core import (
    CompatibilitySpec,
    ConnectorCapability,
    ConnectorDefinitionSpec,
    ConnectorDirection,
    PluginDocumentation,
    PluginManifest,
)
from uip_plugin_sdk import PluginPackage

from uip_plugin_builtin_core.connectors import (
    CsvSourceConnector,
    JsonlSinkConnector,
    JsonSourceConnector,
    RestApiSourceConnector,
    SqlSinkConnector,
    SqlSourceConnector,
    WebhookSinkConnector,
)
from uip_plugin_builtin_core.schemas import (
    CsvSourceConfig,
    JsonlSinkConfig,
    JsonSourceConfig,
    RestApiSourceConfig,
    SqlSinkConfig,
    SqlSourceConfig,
    WebhookSinkConfig,
)

PLUGIN_MANIFEST = PluginManifest(
    plugin_id="uip.builtin.core",
    name="Bộ Đầu Nối Lõi UIP",
    version="0.1.0",
    api_version="1.0.0",
    description=(
        "Cung cấp 7 đầu nối khởi đầu (CSV, JSON/JSONL, REST API, SQL, Webhook) "
        "đạt chuẩn bảo mật SSRF và Path Traversal."
    ),
    author="UIP Platform Team",
    entry_point="uip_plugin_builtin_core.plugin:register_plugin",
    dependencies=["uip-plugin-sdk>=0.1.0", "httpx>=0.27.0"],
    connector_definitions=[
        ConnectorDefinitionSpec(
            connector_id="csv-source",
            name="Đầu vào tệp CSV",
            version="0.1.0",
            direction=ConnectorDirection.SOURCE,
            capabilities=[
                ConnectorCapability.BATCH_READ,
                ConnectorCapability.PAGINATION,
                ConnectorCapability.INCREMENTAL_SYNC,
                ConnectorCapability.CONNECTION_TEST,
            ],
            configuration_schema=CsvSourceConfig.model_json_schema(),
            authentication_types=["none"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="json-source",
            name="Đầu vào tệp JSON / JSONL",
            version="0.1.0",
            direction=ConnectorDirection.SOURCE,
            capabilities=[
                ConnectorCapability.BATCH_READ,
                ConnectorCapability.PAGINATION,
                ConnectorCapability.INCREMENTAL_SYNC,
                ConnectorCapability.CONNECTION_TEST,
            ],
            configuration_schema=JsonSourceConfig.model_json_schema(),
            authentication_types=["none"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="rest-api-source",
            name="Đầu vào REST API JSON",
            version="0.1.0",
            direction=ConnectorDirection.SOURCE,
            capabilities=[
                ConnectorCapability.BATCH_READ,
                ConnectorCapability.PAGINATION,
                ConnectorCapability.INCREMENTAL_SYNC,
                ConnectorCapability.CONNECTION_TEST,
            ],
            configuration_schema=RestApiSourceConfig.model_json_schema(),
            authentication_types=["none", "bearer", "api_key"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="sql-source",
            name="Đầu vào Cơ sở dữ liệu SQL",
            version="0.1.0",
            direction=ConnectorDirection.SOURCE,
            capabilities=[
                ConnectorCapability.BATCH_READ,
                ConnectorCapability.PAGINATION,
                ConnectorCapability.INCREMENTAL_SYNC,
                ConnectorCapability.CONNECTION_TEST,
            ],
            configuration_schema=SqlSourceConfig.model_json_schema(),
            authentication_types=["none"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="jsonl-sink",
            name="Đầu ra tệp JSONL",
            version="0.1.0",
            direction=ConnectorDirection.SINK,
            capabilities=[
                ConnectorCapability.BATCH_WRITE,
                ConnectorCapability.CONNECTION_TEST,
                ConnectorCapability.IDEMPOTENT_DELIVERY,
            ],
            configuration_schema=JsonlSinkConfig.model_json_schema(),
            authentication_types=["none"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="webhook-sink",
            name="Đầu ra Webhook HTTP",
            version="0.1.0",
            direction=ConnectorDirection.SINK,
            capabilities=[
                ConnectorCapability.BATCH_WRITE,
                ConnectorCapability.CONNECTION_TEST,
                ConnectorCapability.IDEMPOTENT_DELIVERY,
            ],
            configuration_schema=WebhookSinkConfig.model_json_schema(),
            authentication_types=["none", "bearer", "api_key"],
            supported_engines=["obsei", "mock"],
        ),
        ConnectorDefinitionSpec(
            connector_id="sql-sink",
            name="Đầu ra Cơ sở dữ liệu SQL",
            version="0.1.0",
            direction=ConnectorDirection.SINK,
            capabilities=[
                ConnectorCapability.BATCH_WRITE,
                ConnectorCapability.CONNECTION_TEST,
                ConnectorCapability.IDEMPOTENT_DELIVERY,
            ],
            configuration_schema=SqlSinkConfig.model_json_schema(),
            authentication_types=["none"],
            supported_engines=["obsei", "mock"],
        ),
    ],
    supported_engines=["obsei", "mock"],
    required_capabilities=["BATCH_PROCESSING"],
    required_permissions=["workspace:read_file", "workspace:write_file", "network:egress"],
    documentation=PluginDocumentation(
        summary="Bộ 7 đầu nối khởi đầu cho tệp cục bộ, REST API, Webhook và SQL.",
        readme_path="README.md",
        examples=["csv-source -> jsonl-sink", "rest-api-source -> webhook-sink"],
    ),
    compatibility=CompatibilitySpec(
        min_python_version="3.11",
        min_core_api_version="1.0.0",
        max_core_api_version="1.9.9",
    ),
)


def register_plugin() -> PluginPackage:
    """Hàm entry point thuộc nhóm `uip.plugins` trả về `PluginPackage` hoàn chỉnh.

    Giá trị trả về:
        Đối tượng `PluginPackage` chứa `PLUGIN_MANIFEST` và factories cho 7 đầu nối.
    """
    return PluginPackage(
        manifest=PLUGIN_MANIFEST,
        source_factories={
            "csv-source": CsvSourceConnector,
            "json-source": JsonSourceConnector,
            "rest-api-source": RestApiSourceConnector,
            "sql-source": SqlSourceConnector,
        },
        sink_factories={
            "jsonl-sink": JsonlSinkConnector,
            "webhook-sink": WebhookSinkConnector,
            "sql-sink": SqlSinkConnector,
        },
    )
