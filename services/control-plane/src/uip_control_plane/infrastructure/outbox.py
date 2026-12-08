"""Ghi sự kiện Transactional Outbox trong cùng giao dịch PostgreSQL/SQLAlchemy."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from uip_control_plane.domain.models import OutboxEvent
from uip_control_plane.infrastructure.orm_models import OutboxEventORM


async def append_outbox_event(
    session: AsyncSession,
    *,
    tenant_id: str | None,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict[str, Any],
    trace_id: str | None = None,
) -> OutboxEvent:
    """Thêm bản ghi `OutboxEvent` vào session hiện hành (chưa commit).

    Mục đích:
        Bảo đảm thao tác tạo Job hoặc DiagnosticTask luôn nguyên tử với sự kiện Outbox
        trong cùng một giao dịch DB; Data Plane Outbox Relay sẽ đọc và phát hành sau.
    """
    domain_event = OutboxEvent(
        tenant_id=tenant_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload,
        trace_id=trace_id,
    )
    row = OutboxEventORM(
        id=domain_event.id,
        tenant_id=domain_event.tenant_id,
        aggregate_type=domain_event.aggregate_type,
        aggregate_id=domain_event.aggregate_id,
        event_type=domain_event.event_type,
        payload_json=dict(domain_event.payload),
        status=domain_event.status,
        trace_id=domain_event.trace_id,
        created_at=domain_event.created_at,
    )
    session.add(row)
    return domain_event
