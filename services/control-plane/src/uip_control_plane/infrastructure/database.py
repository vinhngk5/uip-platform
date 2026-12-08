"""Quản lý kết nối SQLAlchemy 2.x Async và thiết lập ngữ cảnh PostgreSQL RLS."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Khởi tạo `AsyncEngine` và `async_sessionmaker` dùng thống nhất trong Control Plane."""
    engine = create_async_engine(database_url, echo=False, future=True)
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, session_factory


async def set_tenant_rls_context(session: AsyncSession, tenant_id: str | None) -> None:
    """Thiết lập biến phiên `app.current_tenant_id` trên PostgreSQL trong phạm vi giao dịch.

    Mục đích:
        Bảo đảm mọi truy vấn SQL chạy dưới vai trò DB non-superuser đều bị chính sách
        PostgreSQL Row-Level Security (RLS) lọc chặt chẽ theo `tenant_id`.
    """
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": tenant_id or ""},
        )


async def get_session_context(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Generator cung cấp `AsyncSession` cho FastAPI dependency."""
    async with session_factory() as session:
        yield session
