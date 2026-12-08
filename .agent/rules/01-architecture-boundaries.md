---
trigger: always_on
description: Quy tắc bất biến về ranh giới kiến trúc, uv workspace monorepo, Core isolation và phân định Domain cho UIP.
---

# Quy Tắc 01: Ranh Giới Kiến Trúc & Tổ Chức Monorepo

## 1. Cấu trúc `uv` Workspace Monorepo bắt buộc

Mọi mã nguồn Python phải được tổ chức theo cấu trúc workspace của `uv` với `pyproject.toml` gốc và các thành viên tách bạch để ép buộc ranh giới phụ thuộc ngay ở cấp đóng gói:

```text
pm01/
├── pyproject.toml                  # uv workspace root + tooling chung (ruff, mypy/pyright, pytest)
├── packages/
│   ├── uip-core/                   # Domain entities, contracts, capabilities, exceptions
│   ├── uip-plugin-sdk/             # SDK viết Plugin & Connector (chỉ phụ thuộc uip-core)
│   ├── uip-engine-obsei/           # ObseiEngineAdapter & trình ánh xạ Obsei 1.x
│   └── uip-sdk/                    # Python Client SDK cho ứng dụng ngoài (chỉ gọi HTTP API)
├── services/
│   ├── control-plane/              # FastAPI Modular Monolith, SQLAlchemy 2.x, Alembic, Outbox
│   └── data-plane/                 # Celery Workers, Outbox Relay, RuntimeManager, Ephemeral Runner
├── plugins/
│   └── uip-plugin-builtin-core/    # Các connector khởi đầu (CSV, JSON/JSONL, REST API, Webhook, SQL)
└── frontend/                       # React + TypeScript + Vite (Giao diện quản trị Tiếng Việt)
```

## 2. Luật phụ thuộc một chiều (Dependency Inversion)

1. **`uip-core`**:
   - Chỉ được phép phụ thuộc **Python 3.11+ Standard Library** và **`pydantic>=2.0`**.
   - **CẤM TUYỆT ĐỐI** import `fastapi`, `starlette`, `sqlalchemy`, `alembic`, `celery`, `redis`, `docker`, `obsei`, `duckdb`, `httpx`, `requests`, hoặc bất kỳ module nào trong `services/*` hay `plugins/*`.
2. **`uip-plugin-sdk` & `plugins/*`**:
   - Chỉ phụ thuộc `uip-core` và thư viện riêng của connector (ví dụ `httpx` cho REST connector).
   - **CẤM** import `services/control-plane`, `services/data-plane`, hay `uip-engine-obsei`.
3. **`uip-engine-obsei`**:
   - Phụ thuộc `uip-core` và `obsei>=1.1.0,<2.0.0`.
   - **CẤM** sửa mã nguồn nội bộ của `obsei`. **CẤM** để `uip-core` phụ thuộc ngược vào `uip-engine-obsei`.
4. **`uip-sdk`**:
   - Phụ thuộc tối thiểu (`httpx`, `pydantic`). **CẤM** import SQLAlchemy ORM models của Control Plane hay `uip-engine-obsei`.
5. **`services/control-plane`**:
   - Tổ chức theo **Modular Monolith** (`api/`, `application/`, `domain/`, `infrastructure/`, `modules/{identity,tenants,workspaces,plugins,connectors,connections,pipelines,engines,runtimes,jobs,secrets,audit}`).
   - API router **không chứa business logic**; gọi qua Application Services.
   - Không chia mỗi module thành một microservice. Không thực thi workload dài hoặc gọi `obsei`/plugin code trong tiến trình này.

## 3. Phân định rõ các thực thể dễ nhầm lẫn

- **`ConnectorDefinition`**: Bản mô tả kỹ thuật do Plugin cung cấp (ví dụ: `rest-api-source`, `csv-source`, schema cấu hình, capabilities, auth types). Truy cập qua `/api/v1/connectors`.
- **`Connection`**: Cấu hình kết nối có thể tái sử dụng trong một `Workspace` (ví dụ: endpoint base URL + `SecretReference`). Truy cập qua `/api/v1/connections`.
- **`ConnectorInstance`**: Một đầu vào/đầu ra cụ thể đã được gắn `Connection` (hoặc cấu hình cục bộ không cần secret) và tham số đọc/ghi riêng để sử dụng trong `PipelineDefinition`. `IntegrationRecord.connection_id` tham chiếu tới `Connection.id` (nếu có) hoặc định danh kết nối hiệu lực của lần chạy.
- **Synchronous Connector Contracts**: `SourceConnector` và `SinkConnector` giữ chữ ký đồng bộ (`Iterator[IntegrationRecord]`) theo chuẩn thiết kế, trừ khi có lý do bắt buộc được ghi lại trong `DECISION_LOG.md`. Trong khi đó, Control Plane (FastAPI + SQLAlchemy 2.x) dùng thống nhất một mô hình I/O xuyên suốt (khuyến nghị `async` với `psycopg` v3 hoặc `asyncpg`).
