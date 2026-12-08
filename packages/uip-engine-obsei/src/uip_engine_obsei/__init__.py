"""Gói trừu tượng hóa Execution Engine, `ObseiEngineAdapter` và `MockEngineAdapter`."""

from __future__ import annotations

from uip_engine_obsei.bridge import (
    ObseiPluginBridge,
    UipSinkToObseiBridge,
    UipSourceToObseiBridge,
)
from uip_engine_obsei.mappers import (
    compile_obsei_config,
    integration_record_to_obsei_record,
    obsei_record_to_integration_record,
)
from uip_engine_obsei.mock_adapter import MockEngineAdapter
from uip_engine_obsei.obsei_adapter import ObseiEngineAdapter
from uip_engine_obsei.registry import CompatibilityMatrix, EngineRegistry, RegisteredEngine
from uip_engine_obsei.transforms import (
    ConditionalMultiSinkRouter,
    FieldMappingTransform,
    FilterTransform,
    MetadataEnrichmentTransform,
    RoutingConditionRule,
)

__version__ = "0.1.0"

__all__ = [
    "CompatibilityMatrix",
    "ConditionalMultiSinkRouter",
    "EngineRegistry",
    "FieldMappingTransform",
    "FilterTransform",
    "MetadataEnrichmentTransform",
    "MockEngineAdapter",
    "ObseiEngineAdapter",
    "ObseiPluginBridge",
    "RegisteredEngine",
    "RoutingConditionRule",
    "UipSinkToObseiBridge",
    "UipSourceToObseiBridge",
    "__version__",
    "compile_obsei_config",
    "integration_record_to_obsei_record",
    "obsei_record_to_integration_record",
]
