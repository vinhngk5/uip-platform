"""Khởi tạo lược đồ Control Plane ban đầu và chính sách PostgreSQL RLS.

Revision ID: 20261208_0001
Revises:
Create Date: 2026-12-08 11:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from uip_control_plane.infrastructure.orm_models import Base
from uip_control_plane.infrastructure.rls import (
    build_disable_rls_statements,
    build_enable_rls_statements,
)

revision: str = "20261208_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Tạo toàn bộ bảng và kích hoạt `FORCE ROW LEVEL SECURITY` trên PostgreSQL."""
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        for stmt in build_enable_rls_statements():
            op.execute(stmt)


def downgrade() -> None:
    """Gỡ policy RLS (nếu là PostgreSQL) và xóa toàn bộ bảng."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for stmt in build_disable_rls_statements():
            op.execute(stmt)

    Base.metadata.drop_all(bind=bind)
