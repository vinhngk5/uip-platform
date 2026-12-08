"""Tầng Repository Async kèm phân trang và thiết lập ngữ cảnh PostgreSQL RLS."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, TypeVar

from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from uip_control_plane.infrastructure.database import set_tenant_rls_context

TModel = TypeVar("TModel")


async def paginate_query(
    session: AsyncSession,
    *,
    model_cls: type[TModel],
    tenant_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    extra_filters: Sequence[Any] = (),
) -> tuple[list[TModel], int]:
    """Thực thi truy vấn phân trang, lọc `tenant_id` và áp dụng PostgreSQL RLS context.

    Tham số:
        session: Phiên giao dịch SQLAlchemy Async hiện hành.
        model_cls: Lớp ORM cần truy vấn.
        tenant_id: Nếu khác None, kích hoạt `SET LOCAL app.current_tenant_id` và lọc theo tenant.
        page: Số trang (>= 1).
        page_size: Số phần tử mỗi trang.
        sort_by: Tên cột sắp xếp (mặc định `created_at` nếu tồn tại).
        sort_order: `asc` hoặc `desc`.
        extra_filters: Các điều kiện lọc SQLAlchemy bổ sung.

    Giá trị trả về:
        Cặp `(danh_sách_bản_ghi, tổng_số_bản_ghi)`.
    """
    if tenant_id is not None:
        await set_tenant_rls_context(session, tenant_id)

    conditions: list[Any] = list(extra_filters)
    tenant_col = getattr(model_cls, "tenant_id", None)
    if tenant_id is not None and tenant_col is not None:
        conditions.append(tenant_col == tenant_id)

    count_stmt = select(func.count()).select_from(model_cls)
    for cond in conditions:
        count_stmt = count_stmt.where(cond)
    total = int((await session.execute(count_stmt)).scalar_one())

    stmt = select(model_cls)
    for cond in conditions:
        stmt = stmt.where(cond)

    sort_col = getattr(model_cls, sort_by, None)
    if sort_col is not None:
        order_fn = asc if sort_order.lower() == "asc" else desc
        stmt = stmt.order_by(order_fn(sort_col))

    offset = (page - 1) * page_size
    stmt = stmt.offset(offset).limit(page_size)
    rows = list((await session.execute(stmt)).scalars().all())
    return rows, total
