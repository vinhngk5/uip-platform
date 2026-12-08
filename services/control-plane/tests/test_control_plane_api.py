"""Kiểm thử tích hợp toàn diện cho Control Plane (Auth, RBAC, Tenant Isolation, Outbox)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from uip_control_plane.config import ControlPlaneSettings
from uip_control_plane.infrastructure.orm_models import OutboxEventORM
from uip_control_plane.infrastructure.rls import (
    STRICT_TENANT_TABLES,
    build_disable_rls_statements,
    build_enable_rls_statements,
    build_non_superuser_role_sql,
)
from uip_control_plane.main import create_app
from uip_core import SystemRole


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _sample_manifest_payload() -> dict[str, Any]:
    return {
        "plugin_id": "uip.builtin.core",
        "name": "Bộ đầu nối lõi",
        "version": "0.1.0",
        "api_version": "1.0.0",
        "description": "Plugin mẫu kiểm thử Control Plane.",
        "author": "UIP",
        "entry_point": "uip_plugin_builtin_core.plugin:register_plugin",
        "connector_definitions": [
            {
                "connector_id": "rest-api-source",
                "name": "Nguồn REST API",
                "version": "0.1.0",
                "direction": "SOURCE",
                "capabilities": ["PAGINATION", "CONNECTION_TEST"],
                "supported_engines": ["obsei", "mock"],
            }
        ],
        "supported_engines": ["obsei", "mock"],
        "documentation": {"summary": "Tài liệu mẫu."},
    }


async def _issue_token(
    client: httpx.AsyncClient,
    *,
    subject: str,
    tenant_id: str | None,
    roles: list[str],
) -> str:
    resp = await client.post(
        "/api/v1/auth/token",
        json={"subject": subject, "tenant_id": tenant_id, "roles": roles},
    )
    assert resp.status_code == 200
    token: str = resp.json()["access_token"]
    return token


def test_alembic_upgrade_head_on_clean_sqlite_db(tmp_path: Path) -> None:
    """Xác nhận Alembic migration chạy sạch từ đầu trên DB trống."""
    db_file = tmp_path / "alembic_test.db"
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(cfg, "head")
    assert db_file.is_file()


@pytest.mark.anyio
async def test_auth_jwks_api_keys_rbac_and_bilingual_errors(tmp_path: Path) -> None:
    """Kiểm thử Local JWKS JWT, xoay vòng/thu hồi API Key, RBAC và cấu trúc lỗi song ngữ."""
    settings = ControlPlaneSettings(database_url=f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}")
    app = create_app(settings, auto_create_schema=True)

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        health = await client.get("/api/v1/health/live")
        assert health.status_code == 200

        jwks = await client.get("/api/v1/auth/.well-known/jwks.json")
        assert jwks.status_code == 200
        assert len(jwks.json()["keys"]) == 1

        # Thiếu token -> 401 song ngữ
        unauth = await client.get("/api/v1/auth/me")
        assert unauth.status_code == 401
        assert unauth.json()["error_code"] == "AUTHENTICATION_REQUIRED"

        # Token giả mạo -> 401
        forged = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert forged.status_code == 401

        admin_token = await _issue_token(
            client,
            subject="platform_admin",
            tenant_id=None,
            roles=[SystemRole.PLATFORM_ADMIN.value],
        )
        tnt_resp = await client.post(
            "/api/v1/tenants/",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"slug": "acme", "name": "ACME Việt Nam"},
        )
        assert tnt_resp.status_code == 201
        tenant_id = tnt_resp.json()["id"]

        # Viewer không thể tạo Tenant hoặc phê duyệt Plugin -> 403 PERMISSION_DENIED
        viewer_token = await _issue_token(
            client,
            subject="viewer_1",
            tenant_id=tenant_id,
            roles=[SystemRole.VIEWER.value],
        )
        denied = await client.post(
            "/api/v1/tenants/",
            headers={"Authorization": f"Bearer {viewer_token}"},
            json={"slug": "blocked", "name": "Blocked"},
        )
        assert denied.status_code == 403
        assert denied.json()["error_code"] == "PERMISSION_DENIED"
        assert "quyền" in denied.json()["message"]

        # Tạo, xoay vòng và thu hồi API Key bởi Tenant Admin
        tadmin_token = await _issue_token(
            client,
            subject="tenant_admin_1",
            tenant_id=tenant_id,
            roles=[SystemRole.TENANT_ADMIN.value],
        )
        key_create = await client.post(
            "/api/v1/auth/api-keys",
            headers={"Authorization": f"Bearer {tadmin_token}"},
            json={"name": "SDK Key", "roles": [SystemRole.DEVELOPER.value]},
        )
        assert key_create.status_code == 201
        key_id = key_create.json()["id"]
        raw_key = key_create.json()["raw_key"]

        me_key = await client.get("/api/v1/auth/me", headers={"X-API-Key": raw_key})
        assert me_key.status_code == 200
        assert me_key.json()["auth_method"] == "api_key"

        # Xoay vòng khóa -> khóa cũ hết hiệu lực ngay lập tức
        rotated = await client.post(
            f"/api/v1/auth/api-keys/{key_id}/rotate",
            headers={"Authorization": f"Bearer {tadmin_token}"},
        )
        assert rotated.status_code == 200
        new_key_id = rotated.json()["id"]
        new_raw_key = rotated.json()["raw_key"]

        old_rejected = await client.get("/api/v1/auth/me", headers={"X-API-Key": raw_key})
        assert old_rejected.status_code == 401

        new_ok = await client.get("/api/v1/auth/me", headers={"X-API-Key": new_raw_key})
        assert new_ok.status_code == 200

        # Thu hồi khóa mới -> bị từ chối
        revoked = await client.delete(
            f"/api/v1/auth/api-keys/{new_key_id}",
            headers={"Authorization": f"Bearer {tadmin_token}"},
        )
        assert revoked.status_code == 200
        revoked_rejected = await client.get("/api/v1/auth/me", headers={"X-API-Key": new_raw_key})
        assert revoked_rejected.status_code == 401


@pytest.mark.anyio
async def test_cross_tenant_isolation_plugins_verify_outbox_and_idempotency(
    tmp_path: Path,
) -> None:
    """Kiểm chứng cô lập Tenant A vs Tenant B, Outbox `verify_connection` và Job idempotency."""
    settings = ControlPlaneSettings(database_url=f"sqlite+aiosqlite:///{tmp_path / 'cp.db'}")
    app = create_app(settings, auto_create_schema=True)

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        admin_token = await _issue_token(
            client,
            subject="platform_admin",
            tenant_id=None,
            roles=[SystemRole.PLATFORM_ADMIN.value],
        )
        admin_h = {"Authorization": f"Bearer {admin_token}"}

        # Tạo Tenant A và Tenant B
        tnt_a = (
            await client.post("/api/v1/tenants/", headers=admin_h, json={"slug": "ta", "name": "A"})
        ).json()["id"]
        tnt_b = (
            await client.post("/api/v1/tenants/", headers=admin_h, json={"slug": "tb", "name": "B"})
        ).json()["id"]

        # Đưa Plugin qua chuỗi: DISCOVERED -> VALIDATED -> APPROVED -> INSTALLED -> ENABLED
        reg_res = await client.post(
            "/api/v1/plugins/",
            headers=admin_h,
            json={
                "manifest": _sample_manifest_payload(),
                "artifact_uri": "s3://uip/builtin.whl",
                "artifact_sha256": "a" * 64,
            },
        )
        assert reg_res.status_code == 201
        for step in ("validate", "approve", "install", "enable"):
            st_res = await client.post(
                f"/api/v1/plugins/uip.builtin.core/versions/0.1.0/{step}",
                headers=admin_h,
            )
            assert st_res.status_code == 200

        defs = (await client.get("/api/v1/connectors/definitions", headers=admin_h)).json()
        assert defs["total"] == 1
        conn_def_id = defs["items"][0]["id"]

        dev_a_token = await _issue_token(
            client, subject="dev_a", tenant_id=tnt_a, roles=[SystemRole.DEVELOPER.value]
        )
        dev_b_token = await _issue_token(
            client, subject="dev_b", tenant_id=tnt_b, roles=[SystemRole.DEVELOPER.value]
        )
        tadmin_a_token = await _issue_token(
            client, subject="adm_a", tenant_id=tnt_a, roles=[SystemRole.TENANT_ADMIN.value]
        )
        h_a = {"Authorization": f"Bearer {dev_a_token}"}
        h_b = {"Authorization": f"Bearer {dev_b_token}"}
        h_adm_a = {"Authorization": f"Bearer {tadmin_a_token}"}

        # Tenant A tạo Workspace, SecretReference, Connection, Pipeline
        wsp_a = (
            await client.post(
                "/api/v1/workspaces/",
                headers=h_adm_a,
                json={"slug": "prod-a", "name": "Prod A"},
            )
        ).json()["id"]

        sec_a = (
            await client.post(
                "/api/v1/secrets/",
                headers=h_adm_a,
                json={"provider": "docker_secrets", "secret_key": "ta_api_token"},
            )
        ).json()
        assert "raw" not in sec_a

        # Chống SSRF khi tạo Connection
        ssrf_conn = await client.post(
            "/api/v1/connections/",
            headers=h_a,
            json={
                "workspace_id": wsp_a,
                "name": "SSRF Bad",
                "connector_definition_id": conn_def_id,
                "endpoint_config": {"base_url": "http://169.254.169.254/latest"},
            },
        )
        assert ssrf_conn.status_code == 422
        assert ssrf_conn.json()["error_code"] == "SSRF_URL_BLOCKED"

        conn_a_res = await client.post(
            "/api/v1/connections/",
            headers=h_a,
            json={
                "workspace_id": wsp_a,
                "name": "API Khách hàng A",
                "connector_definition_id": conn_def_id,
                "endpoint_config": {"base_url": "https://api.acme-a.example.com"},
                "secret_ref_ids": [sec_a["id"]],
            },
        )
        assert conn_a_res.status_code == 201
        conn_a_id = conn_a_res.json()["id"]

        # verify_connection trả 202 + DiagnosticTask + OutboxEvent (không chạy plugin trong API)
        verify_res = await client.post(f"/api/v1/connections/{conn_a_id}/verify", headers=h_a)
        assert verify_res.status_code == 202
        diag_id = verify_res.json()["id"]
        assert verify_res.json()["status"] == "PENDING"

        # Tạo Pipeline & đưa lên ACTIVE, sau đó gửi Job với Idempotency-Key
        pipe_a = (
            await client.post(
                "/api/v1/pipelines/",
                headers=h_a,
                json={
                    "workspace_id": wsp_a,
                    "name": "Pipeline A",
                    "target_engine": "obsei",
                    "definition_payload": {"inputs": [], "outputs": []},
                },
            )
        ).json()["id"]
        for action in ("validate", "deploy", "activate"):
            res = await client.post(f"/api/v1/pipelines/{pipe_a}/{action}", headers=h_a)
            assert res.status_code == 200

        job_1 = await client.post(
            f"/api/v1/pipelines/{pipe_a}/jobs",
            headers={**h_a, "Idempotency-Key": "idem-run-1"},
        )
        assert job_1.status_code == 202
        job_2 = await client.post(
            f"/api/v1/pipelines/{pipe_a}/jobs",
            headers={**h_a, "Idempotency-Key": "idem-run-1"},
        )
        assert job_2.status_code == 200
        assert job_2.json()["id"] == job_1.json()["id"]

        # Kiểm tra OutboxEvent đã được ghi nguyên tử
        async with app.state.session_factory() as session:
            events = list((await session.execute(select(OutboxEventORM))).scalars().all())
        event_types = {e.event_type for e in events}
        assert {"connection.verify_requested", "job.execution_requested"}.issubset(event_types)

        # === KIỂM TRA CÔ LẬP CHÉO TENANT (Tenant B không thấy/chạm được Tenant A) ===
        assert (await client.get("/api/v1/connections/", headers=h_b)).json()["total"] == 0
        assert (await client.get("/api/v1/pipelines/", headers=h_b)).json()["total"] == 0
        assert (await client.get("/api/v1/jobs/", headers=h_b)).json()["total"] == 0
        assert (await client.get("/api/v1/secrets/", headers=h_b)).json()["total"] == 0

        for method, path in (
            ("GET", f"/api/v1/connections/{conn_a_id}"),
            ("DELETE", f"/api/v1/connections/{conn_a_id}"),
            ("GET", f"/api/v1/pipelines/{pipe_a}"),
            ("GET", f"/api/v1/jobs/{job_1.json()['id']}"),
            ("GET", f"/api/v1/jobs/diagnostics/{diag_id}"),
        ):
            res = await client.request(method, path, headers=h_b)
            assert res.status_code == 404

        cross_query = await client.get(
            f"/api/v1/connections/?tenant_id={tnt_a}",
            headers=h_b,
        )
        assert cross_query.status_code == 403
        assert cross_query.json()["error_code"] == "TENANT_ACCESS_DENIED"

        # Kiểm tra asyncio event loop ổn định
        await asyncio.sleep(0)


def test_postgres_rls_ddl_and_non_superuser_role_sql() -> None:
    """Kiểm tra SQL sinh chính sách RLS và tài khoản non-superuser chuẩn PostgreSQL."""
    enable_stmts = build_enable_rls_statements()
    joined = "\n".join(enable_stmts)
    for table in STRICT_TENANT_TABLES:
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in joined
        assert f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;" in joined
        assert f"CREATE POLICY uip_tenant_isolation_{table}" in joined

    disable_stmts = "\n".join(build_disable_rls_statements())
    assert "DISABLE ROW LEVEL SECURITY" in disable_stmts

    role_sql = build_non_superuser_role_sql("uip_app", "strong-pw")
    assert "NOSUPERUSER" in role_sql
    assert "NOBYPASSRLS" in role_sql
    assert "CREATE ROLE uip_app" in role_sql
