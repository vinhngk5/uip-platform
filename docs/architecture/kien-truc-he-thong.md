# Kiến Trúc Hệ Thống Tổng Thể — Universal Integration Platform

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0**.

## 1. Cấu trúc Monorepo (`uv` Workspace)

Toàn bộ mã nguồn Python của UIP được tổ chức dưới một `uv` workspace monorepo nhằm ép buộc ranh giới phụ thuộc ngay ở cấp độ đóng gói (`pyproject.toml` riêng cho từng gói thành viên), đồng thời chia sẻ cấu hình kiểm thử và phân tích tĩnh (`ruff`, `mypy`, `pytest`) tại gốc.

```text
pm01/
├── pyproject.toml                  # uv workspace root + cấu hình chung (ruff, mypy, pytest)
├── packages/
│   ├── uip-core/                   # Lõi miền & hợp đồng (CHỈ Python 3.11+ stdlib + pydantic>=2.0)
│   ├── uip-plugin-sdk/             # SDK phát triển Plugin & Connector (chỉ phụ thuộc uip-core)
│   ├── uip-engine-obsei/           # ObseiEngineAdapter & trình ánh xạ Obsei 1.x
│   └── uip-sdk/                    # Python Client SDK cho ứng dụng ngoài (chỉ gọi HTTP API)
├── services/
│   ├── control-plane/              # FastAPI Modular Monolith, SQLAlchemy 2.x, Alembic, Outbox
│   └── data-plane/                 # Celery Workers, Outbox Relay, RuntimeManager, Ephemeral Runner
├── plugins/
│   └── uip-plugin-builtin-core/    # Gói plugin khởi đầu (CSV, JSON/JSONL, REST API, Webhook, SQL)
├── frontend/                       # React + TypeScript + Vite (Giao diện quản trị 100% Tiếng Việt)
├── deploy/                         # Dockerfiles, Docker Compose, cấu hình Prometheus/OTel
├── docs/                           # Hệ thống tài liệu kỹ thuật Tiếng Việt & báo cáo Phase
└── tests/                          # Kiểm thử xuyên suốt (Architecture, Integration, Security, E2E)
```

---

## 2. Ranh giới Phụ thuộc (Dependency Rule)

Quy tắc phụ thuộc một chiều đảm bảo tầng nghiệp vụ lõi không bao giờ bị ô nhiễm bởi framework web, ORM hay chi tiết của từng bộ máy thực thi:

```mermaid
flowchart TD
    Frontend["frontend (React + TypeScript)"] -->|"HTTP REST /api/v1/*"| CP["services/control-plane (FastAPI)"]
    SDK["packages/uip-sdk (HTTP Client)"] -->|"HTTP REST /api/v1/*"| CP

    CP --> Core["packages/uip-core (Domain & Contracts)"]
    DP["services/data-plane (Workers & RuntimeManager)"] --> Core
    DP --> EngineObsei["packages/uip-engine-obsei (Obsei 1.x Adapter)"]
    DP --> PluginSDK["packages/uip-plugin-sdk"]

    EngineObsei --> Core
    EngineObsei --> ObseiPkg["Thư viện ngoài: obsei >=1.1.0,<2.0.0"]
    PluginSDK --> Core
    BuiltinPlugin["plugins/uip-plugin-builtin-core"] --> PluginSDK
    BuiltinPlugin --> Core

    Core --> Stdlib["Python 3.11+ stdlib + pydantic >=2.0"]
```

### Quy tắc Cấm Tuyệt Đối (Kiểm chứng tự động bằng Architecture Tests)

| Thành phần | Phụ thuộc cho phép | Phụ thuộc bị cấm |
|---|---|---|
| `packages/uip-core` | Python 3.11+ stdlib, `pydantic>=2.0` | `fastapi`, `starlette`, `sqlalchemy`, `alembic`, `celery`, `redis`, `docker`, `obsei`, `duckdb`, `httpx`, `requests`, `services/*`, `plugins/*` |
| `packages/uip-plugin-sdk` | `uip-core`, thư viện chuẩn đóng gói | `control-plane`, `data-plane`, `uip-engine-obsei`, `sqlalchemy` |
| `plugins/*` | `uip-plugin-sdk`, `uip-core`, thư viện I/O riêng của connector | `control-plane`, `data-plane`, `uip-engine-obsei` |
| `packages/uip-engine-obsei` | `uip-core`, `obsei>=1.1.0,<2.0.0` | `control-plane`, chỉnh sửa mã nguồn nội bộ `obsei` |
| `packages/uip-sdk` | `httpx`, `pydantic>=2.0` | `control-plane` ORM/models, `uip-engine-obsei`, `data-plane` |
| `services/control-plane` | `uip-core`, FastAPI, SQLAlchemy, Alembic | Import/chạy trực tiếp `obsei` hoặc plugin runtime code, truy cập Docker socket |

---

## 3. Ngăn xếp Công nghệ (Tech Stack)

| Lĩnh vực | Công nghệ lựa chọn | Lý do kiến trúc |
|---|---|---|
| Ngôn ngữ & Quản lý gói | Python 3.11+ & `uv` workspace | Tốc độ giải quyết phụ thuộc nhanh, khóa phiên bản đồng nhất (`uv.lock`), tách ranh giới package vật lý. |
| Giao diện API (Control Plane) | FastAPI + Pydantic v2 | Tự động sinh OpenAPI, hiệu năng cao, đồng bộ hoàn toàn với kiểu dữ liệu Pydantic của `uip-core`. |
| ORM & CSDL Metadata | SQLAlchemy 2.x (async) + Alembic + PostgreSQL | Hỗ trợ async nhất quán với FastAPI, có Row-Level Security (RLS) cấp CSDL cho multi-tenancy. |
| Điều phối Job & Hàng đợi | Transactional Outbox + Redis + Celery | Bảo đảm tính nhất quán giữa trạng thái Job trong PostgreSQL và hàng đợi thực thi phân tán. |
| Execution Engine đầu tiên | `obsei >= 1.1.0, < 2.0.0` | Engine phân tích hướng bảo vệ riêng tư thế hệ 1.x với PII redaction, `obsei.yaml` và Encrypted DuckDB. |
| Cô lập Runtime | Docker Engine + Image Digest Allowlist | Cô lập tiến trình plugin/Obsei bằng container non-root, giới hạn CPU/RAM và mạng. |
| Kho lưu trữ đối tượng | MinIO / S3-compatible | Lưu gói wheel plugin, artifact lớn (`artifact_ref`), bản sao lưu an toàn ngoài PostgreSQL. |
| Xác thực & Phân quyền | OIDC (JWT/JWKS) + Local JWKS Dev Issuer + RBAC | Dùng chung một luồng xác thực JWT -> RBAC -> RLS cho cả local dev và production. |
| Giao diện quản trị | React + TypeScript + Vite | Hệ sinh thái mạnh, type-safe, tách biệt hoàn toàn qua REST API `/api/v1/*`, 100% Tiếng Việt. |
| Quan sát & Kiểm tra chất lượng | Structured JSON Log, Prometheus, OpenTelemetry, `pytest`, `ruff`, `mypy` | Đáp ứng đầy đủ tiêu chuẩn vận hành, truy vết phân tán và kiểm thử tự động. |
