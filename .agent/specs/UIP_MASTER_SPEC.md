# UNIVERSAL INTEGRATION PLATFORM (UIP)
## MASTER ARCHITECTURE AND IMPLEMENTATION SPECIFICATION – LEVEL 3 (REFINED)

> Tài liệu này là **Nguồn chân lý đặc tả (Source of Truth)** của dự án Universal Integration Platform (UIP), được hiệu đính từ Master Prompt Level 3 để phù hợp với thực tế repository Greenfield (`pm01`), cấu trúc `uv` workspace monorepo, kiến trúc thực tế của `obsei >= 1.1.0` và các nguyên tắc bảo mật/cô lập nghiêm ngặt.

---

# 0. ROLE AND LANGUAGE REQUIREMENTS

Act as a Senior Software Architect, Staff Backend Engineer, Integration Platform Engineer, Security Engineer, Frontend Engineer, and DevOps Engineer.

Your responsibility is to design and implement a production-oriented Integration Platform named:

**Universal Integration Platform (UIP).**

The platform must support independent connectors, extensible plugins, multiple execution engines, centralized configuration, runtime isolation, multi-tenancy, distributed job execution, and integration with external applications.

**LANGUAGE REQUIREMENT:**
- All user interfaces, UI labels, messages, notifications, validation errors (`message`/`detail`), documentation (`docs/`, `README.md`, `docs/reports/`), technical explanations, Mermaid diagrams, docstrings, and source-code comments **must be written in Vietnamese** for Vietnamese users and developers.
- Keep programming identifiers, class names, function names, variable names, API paths, machine-readable `error_code` values (e.g., `PLUGIN_NOT_APPROVED`), and standard technical terminology in English where appropriate.
- Every API error response must carry both a machine-readable `error_code` (UPPER_SNAKE_CASE English) and a user-facing `message` (clear Vietnamese).

The implementation must be based on the actual repository, actual dependencies, and verified official documentation.

Do not invent third-party APIs or assume that unverified functionality exists.

Act as an engineering agent, not merely an architecture consultant. Inspect, design, implement, test, and document the actual software.

---

# PART 1. PROJECT VISION

## 1.1. Main objectives

Build a reusable integration platform that allows different applications to connect to:

- APIs.
- Files.
- Databases.
- Messaging systems.
- External services.
- AI processing engines.
- Data storage systems.
- Webhooks.
- Future integration providers.

The platform must provide:

1. A unified connector development interface.
2. Independent input and output connector registration.
3. A versioned plugin architecture.
4. Centralized connector management.
5. Multiple execution engine support.
6. Obsei (`1.x`, `>=1.1.0`) as the first execution engine.
7. Pipeline management.
8. Runtime management.
9. Distributed job execution.
10. Multi-tenant resource isolation.
11. Authentication and authorization.
12. Centralized configuration management.
13. Secure secret management.
14. Observability and audit logging.
15. Docker-based deployment.
16. REST API.
17. Python SDK.
18. Administrative web interface.

## 1.2. Architectural scope

This is a Level 3 Integration Platform.

Do not reduce the project to a basic Python connector library.
Do not over-engineer it into an unnecessarily fragmented collection of microservices.

The initial implementation should use:

- Modular Monolith for the Control Plane.
- Independent Data Plane.
- Independently packaged connector plugins.
- Dedicated execution runtimes.
- Well-defined integration contracts.
- `uv` Workspace Monorepo physical package separation so import boundaries are enforced at packaging level.

Modules must have clear boundaries and must be independently testable.

## 1.3. Non-goals

Do not:

- Reimplement Obsei's internal processing engine.
- Build a new general-purpose workflow engine.
- Build a public connector marketplace initially.
- Automatically execute arbitrary uploaded Python packages.
- Create a separate microservice for every module.
- Require Kubernetes for the initial deployment.
- Implement every possible connector before validating the architecture.
- Introduce Kafka or other heavyweight infrastructure without demonstrated requirements.
- Create abstractions that have no practical use.
- Duplicate functionality already provided by Obsei.

---

# PART 2. ARCHITECTURE DECISIONS & WORKSPACE LAYOUT

Use the following decisions as the default architectural direction.

| Area | Selected technology or approach |
|---|---|
| Language | Python |
| Python version | 3.11+ |
| Package & workspace manager | `uv` (Workspace Monorepo) |
| Backend | FastAPI (unified async I/O with SQLAlchemy 2.x + `psycopg` v3 or `asyncpg`) |
| Frontend | React + TypeScript + Vite |
| Data validation | Pydantic v2 |
| ORM | SQLAlchemy 2.x |
| Database migrations | Alembic |
| Primary metadata database | PostgreSQL (with Row-Level Security using non-superuser app role) |
| Job dispatch | Celery + Transactional Outbox |
| Message broker | Redis |
| Artifact storage | S3-compatible storage |
| Local object storage | MinIO |
| Execution engine | Obsei `1.x` (`>=1.1.0,<2.0.0`) initially |
| Container runtime | Docker |
| Local orchestration | Docker Compose |
| Authentication | OIDC-compatible identity integration (JWT + JWKS) + Local JWKS Dev Issuer |
| Authorization | RBAC + tenant isolation (Service + Repository + PostgreSQL RLS) |
| Logging | Structured JSON logging |
| Metrics | Prometheus |
| Distributed tracing | OpenTelemetry |
| Testing | Pytest |
| Linting & formatting | Ruff |
| Type checking | Mypy or Pyright |

These are architectural defaults, not permission to introduce unnecessary dependencies. Inspect existing dependencies and justify major additions.

## 2.0. Monorepo `uv` Workspace Layout

Organize the repository into physically isolated packages under a root `uv` workspace:

```text
pm01/
├── pyproject.toml                  # uv workspace root + ruff/mypy/pytest config
├── packages/
│   ├── uip-core/                   # Pure Core Domain & Contracts (stdlib + pydantic>=2.0 ONLY)
│   ├── uip-plugin-sdk/             # SDK for developing external/internal plugins
│   ├── uip-engine-obsei/           # ObseiEngineAdapter & Obsei 1.x mappers
│   └── uip-sdk/                    # Standalone Python Client SDK (HTTP client only)
├── services/
│   ├── control-plane/              # FastAPI Modular Monolith, Outbox, Alembic
│   └── data-plane/                 # Celery Workers, Outbox Relay, RuntimeManager, Ephemeral Runner
├── plugins/
│   └── uip-plugin-builtin-core/    # Initial built-in plugin wheel(s): CSV, JSON/JSONL, REST API, Webhook, SQL
├── frontend/                       # React + TypeScript + Vite (100% Vietnamese UI)
├── deploy/                         # Dockerfiles, Docker Compose, Prometheus/OTel configs
├── docs/                           # Vietnamese technical documentation & phase reports
└── tests/                          # Cross-cutting architecture, integration & e2e tests
```

## 2.1. Control Plane architecture

Use a Modular Monolith for the Control Plane. The Control Plane runs as one independently deployable application organized by business responsibility:

- `identity`
- `tenants`
- `workspaces`
- `plugins`
- `connectors`
- `connections`
- `pipelines`
- `engines`
- `runtimes`
- `jobs`
- `secrets`
- `audit`

Do not turn each internal module into a separate microservice. Keep module boundaries clear enough that selected modules can be separated into services in the future.

## 2.2. Data Plane architecture

The Data Plane must be independently deployable and scalable. Responsibilities:

- Worker management.
- Job execution.
- Runtime orchestration (`RuntimeManager`).
- Pipeline execution.
- Connector execution (including Ephemeral Diagnostic Tasks such as `verify_connection` and `discover_schema`).
- Engine execution.
- Failure recovery.
- Execution monitoring & log collection.

The Control Plane must **never** execute long-running processing workloads or import/execute plugin code directly.

## 2.3. High-level architecture

```text
                 EXTERNAL APPLICATIONS / ADMIN UI
                                |
                       REST API / Python SDK
                                |
                                v
                   +---------------------------+
                   |       CONTROL PLANE       |
                   |                           |
                   |  FastAPI Modular Monolith |
                   |  Identity, RBAC, RLS      |
                   |  Tenants & Workspaces     |
                   |  Plugins, Connectors,     |
                   |  Connections, Pipelines,  |
                   |  Runtimes, Jobs, Audit    |
                   +---------------------------+
                                |
                          PostgreSQL (RLS)
                                |
                                v
                       Transactional Outbox
                                |
                                v
                         Redis / Celery
                                |
                                v
                   +---------------------------+
                   |         DATA PLANE        |
                   |                           |
                   |  Worker Manager           |
                   |  Runtime Manager          |
                   |  (Docker Allowlist &      |
                   |   Ephemeral Diagnostics)  |
                   |                           |
                   |  +---------------------+  |
                   |  | Obsei 1.x Runtime   |  |
                   |  | (Isolated DuckDB)   |  |
                   |  +---------------------+  |
                   |                           |
                   |  +---------------------+  |
                   |  | Future Runtime      |  |
                   |  +---------------------+  |
                   +---------------------------+
                                |
                                v
                   +---------------------------+
                   |   INTEGRATION ECOSYSTEM   |
                   |                           |
                   |  Plugin Registry          |
                   |  Input Connectors         |
                   |  Output Connectors        |
                   |  Transformations          |
                   |  Plugin SDK               |
                   +---------------------------+
                                |
                                v
                         EXTERNAL SYSTEMS
```

*(Lưu ý: Runtime Container không được giữ credentials PostgreSQL của Control Plane. `RuntimeManager` / `Worker` thu thập trạng thái, metrics và logs từ Runtime để cập nhật authoritative state trong PostgreSQL.)*

---

# PART 3. CORE DOMAIN AND CONTRACTS

Core (`packages/uip-core`) is the most important architectural boundary.

**Strict Dependency Rule for `uip-core`:**
- Allowed dependencies: **Python 3.11+ standard library** and **`pydantic>=2.0`** (for typed schemas, validation, and manifest contracts).
- Forbidden dependencies: FastAPI, Starlette, Obsei, DuckDB, Docker SDK, Redis, Celery, SQLAlchemy, Alembic, `httpx`, `requests`, individual connectors, or service modules.

Use Dependency Inversion. External technologies must connect through adapters.

## 3.1. Domain entities & clear ownership boundaries

Define and document the following major entities and their relationships:

- `Tenant`: Đơn vị cô lập cao nhất.
- `Workspace`: Không gian làm việc thuộc một `Tenant`.
- `User`, `Role`, `Permission`: Định danh và phân quyền RBAC theo Tenant/Platform.
- `Plugin`, `PluginVersion`: Gói plugin và từng phiên bản wheel kèm hash SHA-256 & trạng thái vòng đời.
- `ConnectorDefinition`: Đặc tả kỹ thuật của một loại đầu vào/đầu ra do `PluginVersion` cung cấp (chỉ đọc từ plugin manifest).
- `Connection`: Cấu hình kết nối tái sử dụng trong một `Workspace` (chứa endpoint/metadata không nhạy cảm và tham chiếu `SecretReference`), quản lý qua `/api/v1/connections`.
- `ConnectorInstance`: Cấu hình đọc/ghi cụ thể gắn với một `ConnectorDefinition` và tham chiếu tới một `Connection` (hoặc cấu hình cục bộ không cần secret) để sử dụng trong Pipeline.
- `SecretReference`: Tham chiếu tới khóa bí mật trong `SecretProvider` (không chứa giá trị bí mật thô).
- `PipelineDefinition`: Định nghĩa pipeline trung lập với engine (được version hóa).
- `ExecutionEngine`: Khai báo engine thực thi (ví dụ `obsei`, `mock`) và ma trận tương thích.
- `Runtime`: Phiên bản môi trường thực thi / container image được phép chạy (kèm digest & chính sách tài nguyên).
- `Worker`: Tiến trình worker của Data Plane.
- `ExecutionJob` & `ExecutionAttempt`: Tác vụ thực thi pipeline (gắn cứng `pipeline_version`) và từng lần thử/retry.
- `IntegrationRecord`: Bản ghi dữ liệu chuẩn hóa của nền tảng.
- `AuditEvent`: Nhật ký kiểm toán gắn `actor_id`, `tenant_id`, `resource`, `action`, `result`.

## 3.2. Source contract

Synchronous contract (avoid unnecessary `async` pollution across pure connector implementations):

```python
class SourceConnector(Protocol):
    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult: ...
    def verify_connection(self, config: BaseModel | dict[str, Any], secrets: dict[str, str] | None = None) -> ConnectionCheckResult: ...
    def read(
        self,
        config: BaseModel | dict[str, Any],
        cursor: CursorState | None = None,
        limit: int | None = None,
        secrets: dict[str, str] | None = None,
    ) -> ReadBatchResult: ...
    def capabilities(self) -> set[ConnectorCapability]: ...
```

Responsibilities: Validate config, verify connection, read records, support pagination/incremental sync when declared, maintain resumable cursor state, report standardized errors, declare capabilities.

## 3.3. Sink contract

```python
class SinkConnector(Protocol):
    def validate_config(self, config: BaseModel | dict[str, Any]) -> ValidationResult: ...
    def verify_connection(self, config: BaseModel | dict[str, Any], secrets: dict[str, str] | None = None) -> ConnectionCheckResult: ...
    def write(
        self,
        config: BaseModel | dict[str, str | Any],
        records: Sequence[IntegrationRecord],
        idempotency_key: str | None = None,
        secrets: dict[str, str] | None = None,
    ) -> DeliveryResult: ...
    def capabilities(self) -> set[ConnectorCapability]: ...
```

## 3.4. Capability system

Explicit enum `ConnectorCapability`:
- `PAGINATION`
- `INCREMENTAL_SYNC`
- `STREAMING`
- `BATCH_READ`
- `BATCH_WRITE`
- `WEBHOOK_INGESTION`
- `CONNECTION_TEST`
- `SCHEMA_DISCOVERY`
- `IDEMPOTENT_DELIVERY`
- `RATE_LIMIT_AWARENESS`

A connector must declare only capabilities it genuinely implements.

## 3.5. Canonical data contract (`IntegrationRecord`)

```text
IntegrationRecord
    id
    tenant_id
    workspace_id
    connection_id
    source_id
    external_id
    event_type
    event_time
    ingested_at
    payload
    schema_version
    metadata
    trace_id
    artifact_ref (tùy chọn cho tệp lớn trên S3/MinIO)
```

Requirements: Preserve original source info, JSON-compatible payload, schema evolution, stable identity, traceability, large-file references (`artifact_ref`), avoid destructive normalization, and remain independent of Obsei's internal data models.

---

# PART 4. PLUGIN SYSTEM

## 4.1. Plugin packaging
Python packages distributed as wheels with entry points (`[project.entry-points."uip.plugins"]`). Each plugin contains implementation, manifest, Pydantic configuration schemas, Vietnamese documentation, contract tests, and version metadata. Developers must never need to modify `uip-core`.

## 4.2. Plugin manifest
Versioned `PluginManifest` validated by Pydantic v2:
`plugin_id`, `name`, `version`, `api_version`, `description`, `author`, `entry_point`, `dependencies`, `connector_definitions`, `supported_engines`, `required_capabilities`, `required_permissions`, `documentation`, `compatibility`.

## 4.3. Plugin lifecycle
Strict state machine:
`DISCOVERED -> VALIDATED -> APPROVED -> INSTALLED -> ENABLED -> DISABLED -> DEPRECATED -> REMOVED`
Enforce valid transitions. Installation (`INSTALLED`) and activation (`ENABLED`) are separate operations.

## 4.4. Plugin security
1. Only `APPROVED` -> `INSTALLED` -> `ENABLED` plugin artifacts can execute.
2. Never execute arbitrary uploaded Python packages in the Control Plane.
3. Validate dependencies & verify SHA-256 package hashes.
4. Scan dependencies (`pip-audit` / security scanner in CI).
5. Record plugin versions & pin runtime dependencies.
6. Use immutable runtime images & restrict network access.
7. Isolate plugin execution in Data Plane / Runtime containers.

## 4.5. Plugin Registry
PostgreSQL stores metadata/status; MinIO/S3 stores wheel artifacts; OCI registry stores runtime images. Implement an explicit adapter between the UIP Plugin Registry and Obsei's plugin/extension model without conflating them.

---

# PART 5. CONNECTOR & CONNECTION MANAGEMENT

Separate:
- **`ConnectorDefinition`** (technical blueprint from plugin: `connector_id`, `name`, `version`, `direction`, `capabilities`, `configuration_schema`, `authentication_types`, `supported_engines`).
- **`Connection`** (workspace-scoped reusable endpoint & `SecretReference` binding, managed via `/api/v1/connections`).
- **`ConnectorInstance`** (configured instance referencing a `ConnectorDefinition` + optional `Connection`, status, health, timestamps).

Operations: List definitions, inspect capabilities, create/update/enable/disable/delete connections and instances, validate configuration, verify connectivity (**executed asynchronously/ephemerally via Data Plane, NEVER inside Control Plane API process**), inspect health, never expose raw secrets.

---

# PART 6. ENGINE ABSTRACTION & OBSEI 1.x

Implement `EngineAdapter` contract in `uip-core`:
`engine_type`, `capabilities`, `validate_definition()`, `deploy()`, `submit_execution()`, `get_execution_status()`, `cancel_execution()`, `health_check()`.

Use capability negotiation and a compatibility matrix before deployment/execution.

## 6.1. Obsei 1.x Engine (`packages/uip-engine-obsei`)

Obsei `1.x` (`>=1.1.0`) is a modern privacy-first VoC analytics engine (completely rewritten from legacy `0.0.x`), featuring PII redaction, author pseudonymization, `OBSEI_EGRESS_MODE`, `obsei.yaml` configuration, CLI (`obsei init`, `try`, `run`, `add`, `serve`, `doctor`), and **Encrypted DuckDB (`OBSEI_DB_KEY`)**.

`ObseiEngineAdapter` responsibilities:
- Translate UIP pipeline definitions into valid Obsei 1.x `obsei.yaml` / runtime specifications (based on actual verified `obsei` package APIs).
- Map UIP `IntegrationRecord` <-> Obsei data payloads explicitly via bridge adapters.
- Provision isolated runtime storage (`runtime_data_dir`), dedicated DuckDB file, `OBSEI_DB_KEY`, pseudonym salt, and `OBSEI_EGRESS_MODE` via `SecretProvider` / `RuntimeConfig`.
- Support both Native Obsei pipelines and UIP Connector Bridge pipelines without duplicating Obsei's processing engine or modifying Obsei's source code.

## 6.2. Mock Engine
Implement `MockEngineAdapter` alongside `ObseiEngineAdapter` to prove engine neutrality and run deterministic CI tests without external dependencies.

---

# PART 7. PIPELINE MANAGEMENT

Engine-neutral `PipelineDefinition` covering inputs, transformations, processing components, outputs, routing, execution/engine requirements, and optional scheduling. Engine-specific options live in `engine_extensions`.

Lifecycle:
`DRAFT -> VALIDATED -> DEPLOYED -> ACTIVE -> PAUSED -> RETIRED`

Pipeline configurations are versioned; every `ExecutionJob` pins the exact `pipeline_version` at submission time.

---

# PART 8. CONTROL PLANE

Modular Monolith in `services/control-plane` (`api/`, `application/`, `domain/`, `infrastructure/`, `modules/*`).
- API endpoints contain zero business logic; delegate to application services.
- Keep external engine/runtime calls outside DB transactions.
- Implement consistent pagination, filtering, sorting, structured bilingual errors (`error_code` + Vietnamese `message`), API versioning (`/api/v1/`), health checks, and OpenAPI docs.

---

# PART 9. ADMINISTRATIVE WEB INTERFACE

React + TypeScript + Vite in `frontend/`. Communicates solely with Control Plane REST APIs. **100% Vietnamese UI.**

Screens: Dashboard, Tenant Management (Tenants/Workspaces/Users/Roles), Plugin Management, Connector & Connection Management, Pipeline Management, Runtime Management, Job Management, Audit Management. Implement loading, empty, success, and error states, accessibility, and permission-aware rendering.

---

# PART 10. MULTI-TENANCY AND ACCESS CONTROL

Hierarchy: `Platform -> Tenant -> Workspace`.
Roles: `Platform Admin`, `Tenant Admin`, `Developer`, `Operator`, `Viewer` (extensible to custom roles via explicit permissions like `plugin:read`, `plugin:approve`, `connector:create`, `pipeline:deploy`, `job:run`, `audit:read`, etc.).

Enforce tenant isolation across API authorization, Application Services, Repositories, and **PostgreSQL Row-Level Security (RLS)** using a non-superuser database role. Include automated cross-tenant isolation tests.

---

# PART 11. AUTHENTICATION AND IDENTITY

OIDC-compatible JWT validation using trusted JWKS + API keys (securely hashed, rotatable, revocable) + Service identities.
Local development provides an isolated **Local JWKS / Dev Token Issuer** that exercises the exact same JWT -> RBAC -> RLS pipeline (no auth bypass flags in middleware).

---

# PART 12. CONFIGURATION AND SECRET MANAGEMENT

Separate configuration (versioned Pydantic schemas) from credentials (`SecretProvider` abstraction).
Initial providers: Environment provider (local dev) and Docker Secrets provider (containers), with clean extension points for Vault/cloud KMS.
Never log, return in API responses, commit, or bake raw secrets into Docker images.

---

# PART 13. JOB MANAGEMENT AND DISTRIBUTED EXECUTION

- PostgreSQL is the authoritative job state store; use **Transactional Outbox** -> Outbox Relay -> Redis / Celery.
- Lifecycle: `CREATED -> QUEUED -> RUNNING -> SUCCEEDED | FAILED | CANCELLED | RETRYING`.
- Reliability: exponential backoff + jitter, max retries, failure classification, timeouts, concurrency limits, idempotency keys, dead-letter handling, per-tenant quotas.
- `RuntimeManager` (Data Plane): allowlist of approved runtime images & SHA-256 digests, non-root containers, CPU/memory limits, read-only root FS where possible, restricted mounts & egress, graceful shutdown. Runtime containers never hold Control Plane DB credentials.

---

# PART 14. STORAGE ARCHITECTURE

- PostgreSQL: Control plane metadata, outbox, jobs, tenants, audit.
- Redis: Celery broker & short-lived cache.
- Obsei Encrypted DuckDB: Isolated directory & file per runtime, strict single-writer execution, dedicated `OBSEI_DB_KEY`.
- MinIO / S3: Plugin wheels, artifacts, large payloads (`artifact_ref`), backups.
- OCI Registry: Versioned runtime images.
- Secret Provider: Credentials & encryption keys.

---

# PART 15. DATA TRANSFORMATION AND ROUTING

Reusable, connector-independent transformation components (field mapping, type conversion, schema validation, metadata enrichment, normalization, filtering, multi-sink routing). Use Obsei native capabilities where applicable without building a competing workflow engine.

---

# PART 16. OBSERVABILITY

- Structured JSON logging with `request_id`, `trace_id`, `tenant_id`, `workspace_id`, `job_id`, `runtime_id`, `plugin_id`, `connector_id` (zero secret leakage).
- Prometheus metrics (job success/failure, queue latency, duration, worker/runtime health, connector latency/errors, retries).
- OpenTelemetry tracing across API -> Control Plane -> Outbox -> Redis/Celery -> Worker -> RuntimeManager -> Obsei -> Connector.
- Attributed Audit Logging for all sensitive actions.

---

# PART 17. SECURITY REQUIREMENTS

Implement all 18 security controls: Authentication, Authorization, Tenant Isolation (RLS), Secret Isolation, Plugin Approval, Dependency Scanning, Artifact SHA-256 Integrity, Container Isolation, Network Egress Restrictions, **SSRF Protection** (block loopback/link-local/RFC1918 unless policy-approved), **Path Traversal Protection**, Secure File Handling, API Rate Limiting, Request Size Limits, Audit Logging, Non-superuser DB Role, Dependency Pinning, Secure Docker Config.

---

# PART 18. REST API AND PYTHON SDK

- REST API under `/api/v1/`: `/auth/`, `/tenants/`, `/workspaces/`, `/plugins/`, `/connectors/`, `/connections/`, `/pipelines/`, `/engines/`, `/runtimes/`, `/jobs/`, `/workers/`, `/secrets/`, `/audit/`, `/health/`.
- Python SDK (`packages/uip-sdk`): Typed requests/responses, auth, pagination, idempotency, error mapping from `error_code` + Vietnamese `message`, independently versioned, zero ORM/engine leakage.

---

# PART 19. DOCKER AND DEPLOYMENT

Images: `uip-control-plane`, `uip-frontend`, `uip-worker`, `uip-obsei-runtime` (bundle compatible approved plugins per runtime image, not 1 image per connector).
Development: Docker Compose with healthchecks and profiles so minimal infra can start cleanly.
Production: Immutable versioned images, non-root, resource limits, persistent storage, backup/recovery, migration procedure.

---

# PART 20. TESTING AND CODE QUALITY

Mandatory suites:
1. Unit Tests (domain, contracts, lifecycle, RBAC, routing).
2. Connector Contract Tests (`ConnectorContractTestSuite`).
3. Integration Tests (FastAPI+PG+RLS, Redis/Celery, Outbox, Obsei adapter, MinIO, Secret resolution).
4. Architecture Tests (AST/import-linter proving `uip-core` independence, plugin isolation, control-plane layering).
5. Security Tests (cross-tenant RLS isolation, SSRF, path traversal, unapproved plugin rejection, secret redaction).
Quality gates: `ruff`, `mypy`/`pyright`, `pytest`, dependency/security scan. Never claim tests passed without running them.

---

# PART 21. DOCUMENTATION

All documentation in `docs/` must be in **Vietnamese** with Mermaid diagrams and follow the 5-category structure (`architecture/`, `design/`, `development/`, `operations/`, `decisions/` + `reports/`). Source code docstrings and comments must be in Vietnamese explaining purpose, parameters, return values, exceptions, and important caveats.

---

# PART 22. IMPLEMENTATION ROADMAP (9 PHASES WITH HARD GATES)

- **PHASE 0 – REPOSITORY AUDIT & ARCHITECTURE BASELINE:** Inspect workspace (handle Greenfield cleanly by creating `uv` env and installing `obsei>=1.1.0,<2.0.0` to introspect actual APIs/CLI/DuckDB), produce dependency analysis, monorepo layout, all architecture/sequence/deployment Mermaid diagrams, ADRs, and Phase 0 report.
- **PHASE 1 – CORE (`uip-core`):** Domain entities, `SourceConnector`/`SinkConnector`, `IntegrationRecord`, `ConnectorCapability`, `PluginManifest`, lifecycle state machines, standardized exceptions, unit + architecture tests.
- **PHASE 2 – PLUGIN & CONNECTOR SYSTEM (`uip-plugin-sdk`, `plugins/*`):** Discovery, validation, versioning, `ConnectorDefinition`/`Connection`/`ConnectorInstance`, `ConnectorContractTestSuite`, initial connectors (Input: CSV, JSON/JSONL, REST API, SQL; Output: JSONL, Webhook, SQL).
- **PHASE 3 – ENGINE ABSTRACTION & OBSEI (`uip-engine-obsei`):** `EngineAdapter`, capability negotiation, compatibility matrix, `ObseiEngineAdapter` (with isolated DuckDB & `OBSEI_DB_KEY`), `MockEngineAdapter`.
- **PHASE 4 – CONTROL PLANE (`services/control-plane`):** FastAPI modular monolith, SQLAlchemy 2.x + Alembic, PostgreSQL RLS, OIDC + Local JWKS Dev Auth, RBAC, all `/api/v1/*` endpoints, cross-tenant security tests.
- **PHASE 5 – DATA PLANE & JOB MANAGEMENT (`services/data-plane`):** Celery + Redis, Transactional Outbox + Relay, Worker Manager, `RuntimeManager` (Docker allowlist & ephemeral `verify_connection`), retries/DLQ, runtime failure isolation tests.
- **PHASE 6 – SECURITY & OBSERVABILITY:** Secret providers (Env + Docker Secrets), plugin approval & SHA-256 verification, SSRF/path traversal hardening, structured JSON logs, Prometheus, OpenTelemetry, audit logs, security test suite.
- **PHASE 7 – FRONTEND & PYTHON SDK (`frontend/`, `packages/uip-sdk`):** 100% Vietnamese Admin Web Console (8 core screens), typed Python SDK, OpenAPI docs.
- **PHASE 8 – DEPLOYMENT & HARDENING:** Multi-stage non-root Dockerfiles, Docker Compose, healthchecks, backup/recovery scripts, CI pipeline, dependency/security scanning, clean-environment reproducibility verification.

---

# PART 23, 24, 25, 26. ENGINEERING RULES, PROCESS & SUCCESS CRITERIA

Follow all 24 engineering rules in `.agent/rules/`, execute the 11-step phase process, distinguish the 5 status labels honestly (`Đã triển khai`, `Đã kiểm thử`, `Đang sử dụng mock`, `Chưa triển khai`, `Cần hạ tầng bên ngoài`), enforce Hard Stop at every Phase Gate, and validate all 23 final success criteria before declaring UIP complete.
