"""Các thành phần chuyển đổi (`TransformationStep`) và định tuyến (`Router`) trung lập Engine."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from pydantic import JsonValue
from uip_core import IntegrationRecord


class FieldMappingTransform:
    """Ánh xạ đổi tên hoặc sao chép khóa trong `IntegrationRecord.payload`."""

    def __init__(
        self,
        mapping: Mapping[str, str],
        *,
        drop_unmapped: bool = False,
        step_name: str = "field_mapping",
    ) -> None:
        self._mapping = dict(mapping)
        self._drop_unmapped = drop_unmapped
        self._name = step_name

    @property
    def name(self) -> str:
        """Tên định danh bước chuyển đổi."""
        return self._name

    def transform(self, records: Sequence[IntegrationRecord]) -> list[IntegrationRecord]:
        """Áp dụng ánh xạ tên trường lên từng `IntegrationRecord` mà không làm hỏng dữ liệu gốc."""
        transformed: list[IntegrationRecord] = []
        for record in records:
            new_payload: dict[str, JsonValue] = {} if self._drop_unmapped else dict(record.payload)
            for src_key, dst_key in self._mapping.items():
                if src_key in record.payload:
                    new_payload[dst_key] = record.payload[src_key]
            transformed.append(record.model_copy(update={"payload": new_payload}))
        return transformed


class FilterTransform:
    """Lọc danh sách `IntegrationRecord` theo hàm vị từ an toàn."""

    def __init__(
        self,
        predicate: Callable[[IntegrationRecord], bool],
        *,
        step_name: str = "filter",
    ) -> None:
        self._predicate = predicate
        self._name = step_name

    @property
    def name(self) -> str:
        """Tên định danh bước lọc."""
        return self._name

    def transform(self, records: Sequence[IntegrationRecord]) -> list[IntegrationRecord]:
        """Giữ lại các bản ghi thỏa mãn `predicate`."""
        return [record for record in records if self._predicate(record)]


class MetadataEnrichmentTransform:
    """Bổ sung cặp khóa/giá trị siêu dữ liệu vào `IntegrationRecord.metadata`."""

    def __init__(
        self,
        extra_metadata: Mapping[str, JsonValue],
        *,
        step_name: str = "metadata_enrichment",
    ) -> None:
        self._extra = dict(extra_metadata)
        self._name = step_name

    @property
    def name(self) -> str:
        """Tên định danh bước làm giàu siêu dữ liệu."""
        return self._name

    def transform(self, records: Sequence[IntegrationRecord]) -> list[IntegrationRecord]:
        """Hợp nhất `extra_metadata` vào `metadata` của mỗi bản ghi."""
        return [
            record.model_copy(update={"metadata": {**record.metadata, **self._extra}})
            for record in records
        ]


@dataclass(frozen=True)
class RoutingConditionRule:
    """Quy tắc định tuyến dựa trên trường trong `payload` hoặc `metadata`."""

    field_path: str
    expected_value: JsonValue
    target_sink_ids: tuple[str, ...]


class ConditionalMultiSinkRouter:
    """Bộ định tuyến đa đích (`Router`) dựa trên quy tắc điều kiện có thứ tự và nhánh mặc định."""

    def __init__(
        self,
        rules: Sequence[RoutingConditionRule],
        *,
        default_sinks: Sequence[str] = (),
    ) -> None:
        self._rules = list(rules)
        self._default_sinks = list(default_sinks)

    def _lookup_field(self, record: IntegrationRecord, path: str) -> JsonValue | None:
        """Truy xuất giá trị từ `payload` hoặc `metadata` theo đường dẫn phân cách dấu chấm."""
        if path.startswith("metadata."):
            current: object = record.metadata
            parts = path.split(".")[1:]
        elif path.startswith("payload."):
            current = record.payload
            parts = path.split(".")[1:]
        else:
            current = record.payload
            parts = path.split(".")

        for part in parts:
            if isinstance(current, Mapping) and part in current:
                current = current[part]
            else:
                return None
        return current  # type: ignore[return-value]

    def route(
        self,
        record: IntegrationRecord,
        available_sink_ids: Sequence[str],
    ) -> list[str]:
        """Xác định các đầu nối đích tiếp nhận `record` trong danh sách khả dụng."""
        available = set(available_sink_ids)
        for rule in self._rules:
            if self._lookup_field(record, rule.field_path) == rule.expected_value:
                return [sink_id for sink_id in rule.target_sink_ids if sink_id in available]
        return [sink_id for sink_id in self._default_sinks if sink_id in available]
