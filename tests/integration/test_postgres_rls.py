"""Kiểm thử cô lập đa người thuê thật trên PostgreSQL Row-Level Security (RLS).

Lưu ý:
    Bài kiểm thử này yêu cầu một PostgreSQL server thực tế có người dùng non-superuser
    (không mang quyền BYPASSRLS) và được kích hoạt qua biến môi trường `UIP_TEST_DATABASE_URL`.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from uip_control_plane.infrastructure.database import (
    create_engine_and_sessionmaker,
    set_tenant_rls_context,
)
from uip_control_plane.infrastructure.orm_models import Base, ConnectionORM, TenantORM, WorkspaceORM
from uip_control_plane.infrastructure.rls import build_enable_rls_statements

PG_TEST_URL = os.environ.get("UIP_TEST_DATABASE_URL")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.skipif(
    not PG_TEST_URL or "postgresql" not in PG_TEST_URL,
    reason="Cần biến UIP_TEST_DATABASE_URL trỏ tới PostgreSQL server thật có user non-superuser.",
)
async def test_postgres_rls_isolates_tenants_without_where_clause() -> None:
    """Chứng minh PostgreSQL RLS chặn đọc chéo Tenant B ngay cả khi SQL không có WHERE."""
    assert PG_TEST_URL is not None
    engine, session_factory = create_engine_and_sessionmaker(PG_TEST_URL)

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            for stmt in build_enable_rls_statements():
                await conn.execute(text(stmt))

        tnt_a = f"tnt_rls_a_{uuid4().hex[:8]}"
        tnt_b = f"tnt_rls_b_{uuid4().hex[:8]}"

        async with session_factory() as session:
            assert isinstance(session, AsyncSession)
            session.add_all(
                [
                    TenantORM(id=tnt_a, slug=f"slug-a-{tnt_a}", name="Tenant A"),
                    TenantORM(id=tnt_b, slug=f"slug-b-{tnt_b}", name="Tenant B"),
                ]
            )
            await session.commit()

        async with session_factory() as session:
            await set_tenant_rls_context(session, tnt_a)
            session.add(
                WorkspaceORM(id=f"wsp_a_{uuid4().hex[:8]}", tenant_id=tnt_a, slug="a", name="A")
            )
            await session.commit()

        async with session_factory() as session:
            await set_tenant_rls_context(session, tnt_b)
            session.add(
                WorkspaceORM(id=f"wsp_b_{uuid4().hex[:8]}", tenant_id=tnt_b, slug="b", name="B")
            )
            await session.commit()

        # Truy vấn SELECT thô KHÔNG có điều kiện WHERE dưới context của Tenant A
        async with session_factory() as session:
            await set_tenant_rls_context(session, tnt_a)
            rows = (await session.execute(text("SELECT tenant_id FROM workspaces"))).fetchall()
            assert len(rows) >= 1
            assert all(row[0] == tnt_a for row in rows)
            assert ConnectionORM.__tablename__ == "connections"
    finally:
        await engine.dispose()
