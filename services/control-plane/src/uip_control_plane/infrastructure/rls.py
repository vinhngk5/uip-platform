"""Câu lệnh SQL DDL chuẩn hóa cho PostgreSQL Row-Level Security (RLS) và vai trò non-superuser."""

from __future__ import annotations

STRICT_TENANT_TABLES: tuple[str, ...] = (
    "workspaces",
    "secret_references",
    "connections",
    "connector_instances",
    "pipelines",
    "execution_jobs",
    "execution_attempts",
    "diagnostic_tasks",
    "api_keys",
)

MIXED_TENANT_TABLES: tuple[str, ...] = (
    "roles",
    "users",
    "outbox_events",
    "audit_events",
)


def build_enable_rls_statements() -> list[str]:
    """Sinh các câu lệnh SQL bật `ENABLE` và `FORCE ROW LEVEL SECURITY` trên PostgreSQL."""
    statements: list[str] = []

    for table in STRICT_TENANT_TABLES:
        statements.append(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        statements.append(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        statements.append(
            f"CREATE POLICY uip_tenant_isolation_{table} ON {table} "
            "USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), ''));"
        )

    for table in MIXED_TENANT_TABLES:
        statements.append(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        statements.append(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        statements.append(
            f"CREATE POLICY uip_tenant_isolation_{table} ON {table} "
            "USING ("
            "tenant_id IS NULL OR "
            "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')"
            ") "
            "WITH CHECK ("
            "tenant_id IS NULL OR "
            "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')"
            ");"
        )

    return statements


def build_disable_rls_statements() -> list[str]:
    """Sinh câu lệnh gỡ bỏ policy RLS khi rollback Alembic."""
    statements: list[str] = []
    for table in STRICT_TENANT_TABLES + MIXED_TENANT_TABLES:
        statements.append(f"DROP POLICY IF EXISTS uip_tenant_isolation_{table} ON {table};")
        statements.append(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        statements.append(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
    return statements


def build_non_superuser_role_sql(role_name: str, password: str) -> str:
    """Sinh SQL tạo tài khoản PostgreSQL non-superuser (không `BYPASSRLS`) cho ứng dụng."""
    escaped_pw = password.replace("'", "''")
    return (
        f"CREATE ROLE {role_name} WITH LOGIN PASSWORD '{escaped_pw}' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;\n"
        f"GRANT USAGE ON SCHEMA public TO {role_name};\n"
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role_name};\n"
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role_name};"
    )
