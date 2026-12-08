# Báo Cáo Nghiệm Thu Phase 0 — Kiểm Toán Repository & Nền Tảng Kiến Trúc

- **Dự án:** Universal Integration Platform (UIP) — Level 3
- **Phase:** Phase 0 — Kiểm toán Repository & Nền tảng Kiến trúc
- **Ngày hoàn thành:** 2026-12-08
- **Trạng thái cổng kiểm duyệt:** `AWAITING_REVIEW`

---

## 1. Tóm tắt Mục tiêu Phase 0

1. Kiểm toán trạng thái thực tế của workspace Greenfield `/home/vinhnguyen/Workspace/Project/pm01` và hạ tầng công cụ trên máy cục bộ.
2. Khởi tạo cấu hình `uv` workspace root (`pyproject.toml`) tối thiểu để cài đặt và kiểm chứng trực tiếp gói `obsei>=1.1.0,<2.0.0` (tuyệt đối không viết trước mã nguồn nghiệp vụ của Phase 1+).
3. Introspect trực tiếp cấu trúc mã nguồn, CLI, schema `obsei.yaml` và cơ chế Encrypted DuckDB (`OBSEI_DB_KEY`, `OBSEI_EGRESS_MODE`) của `obsei` thực tế.
4. Hoàn thiện bộ tài liệu kiến trúc Tiếng Việt kèm sơ đồ Mermaid (`docs/architecture/`, `docs/design/domain-model.md`, `docs/design/plugin-system.md`, `docs/design/engine-abstraction.md`) và các quyết định kiến trúc `docs/decisions/ADR-001`..`ADR-008`.

---

## 2. Kết quả Kiểm toán Repository & Môi trường Thực tế

### 2.1. Trạng thái Workspace

- Workspace thuộc dạng **Greenfield đã chuẩn bị khung điều phối**:
  - Đã có sẵn: `AGENTS.md`, `README.md`, `.gitignore`, `.agent/` (`rules/`, `skills/`, `specs/UIP_MASTER_SPEC.md`, `prompts/`, `state/`), và các tệp khung placeholder trong `docs/`.
  - Chưa có mã nguồn nghiệp vụ, chưa có `packages/`, `services/`, `plugins/`, `frontend/`, `tests/`, Dockerfiles và chưa khởi tạo Git repository (`not a git repo`).

### 2.2. Môi trường Công cụ Cục bộ

| Thành phần | Kết quả kiểm chứng thực tế | Ghi chú |
|---|---|---|
| Python hệ thống | `Python 3.12.3` | Đạt yêu cầu `>=3.11` |
| `uv` | `uv 0.12.5` (`/home/vinhnguyen/.local/bin/uv`) | Tạo `.venv` với `CPython 3.14.7` và khóa `uv.lock` |
| Docker CLI / Compose | `Docker 29.10.0`, `Docker Compose v5.8.0` | Có sẵn CLI; `/var/run/docker.sock` không chạy/không truy cập được trong sandbox |
| Node.js | `v26.14.0` | Sẵn sàng cho Frontend tại Phase 7 |

---

## 3. Kết quả Kiểm chứng Thực tế Gói `obsei` (`1.1.1`)

Quá trình chạy `uv sync --group obsei-probe --group dev` đã cài đặt thành công `obsei==1.1.1` cùng 52 gói phụ thuộc (bao gồm `duckdb==1.5.6`, `pydantic==2.14.4`, `httpx==0.29.0`, `mcp==2.3.0`, `pytest==9.2.0`, `ruff==0.17.6`, `mypy==2.4.1`).

### Bằng chứng Đã Kiểm Chứng Trực Tiếp

- **Phiên bản & vị trí:** `obsei.__version__ == "1.1.1"` tại `.venv/lib/python3.14/site-packages/obsei/__init__.py`.
- **CLI Commands (`uv run obsei --help`):** `version`, `doctor`, `schema`, `forget`, `audit`, `export`, `init`, `run`, `try`, `mcp`, `serve`, `themes`, `ask`, `eval`, `reprocess`, `correct`, `studio`, `demo`, `integrations`, `add`, `check`, `alerts`, `approvals`, `models`, `plugin`.
- **Cấu hình `obsei.yaml` (`obsei.config.ObseiConfig`):** `version: 1`, `store` (`StoreConfig`), `privacy` (`PrivacyConfig`), `egress` (`EgressPolicy`), `llms` (`LlmEndpoint`: `openai`/`decision`/`local`), `themes`, `access`, `ask_llm`, `ask_judge`, `plugins`, `pipelines` (`PipelineConfig`), `alerts`. Secrets không ghi trực tiếp trong `obsei.yaml` mà đọc qua trường `*_env` hoặc `.obsei/secrets.env`.
- **Encrypted DuckDB Single-Writer (`obsei/store/duckdb_store.py`):**
  - Docstring xác nhận: *"Single-file DuckDB store, encrypted at rest by default. DuckDB allows one writer process."*
  - Biến môi trường bắt buộc khi mã hóa: `OBSEI_DB_KEY` (tối thiểu `MIN_KEY_LENGTH = 16` ký tự) truyền vào `ATTACH ... (ENCRYPTION_KEY ...)`; hoặc phải bật tường minh `store.unencrypted: true`.
  - Hỗ trợ `OBSEI_DUCKDB_EXTENSIONS` cho cài đặt extension offline (`httpfs`/crypto).
- **Ẩn danh hóa & Chính sách Egress:**
  - `OBSEI_PSEUDONYM_SALT` (`MIN_SALT_BYTES = 16` bytes) tạo HMAC-SHA256 `psn_<32 hex>` (`obsei.privacy.pseudonym`).
  - `OBSEI_EGRESS_MODE` (`air_gapped` mặc định, `private`, `hybrid`) và `OBSEI_EGRESS_ALLOW` (`obsei.llm.egress.EgressPolicy`).
- **Hợp đồng & Registry nội bộ:**
  - `obsei.core.record.Record` (`rec_<32 hex>`, `SourceRef`, `Author`, `Enrichment`, `schema_version="0.1"`).
  - `obsei.core.protocols` (`Source`, `Enricher`, `Sink`, `Verifies`, `Binds`, `Drops`, `Alerts`, `ReportsErrors`, `OpensIssues`).
  - `obsei.core.registry.Registry` dùng entry-point group `"obsei.plugins"`.

---

## 4. Bảng Kiểm Acceptance Criteria của Phase 0

| Tiêu chí Nghiệm thu | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| Kiểm tra toàn bộ workspace hiện tại và ghi nhận trạng thái Greenfield | Đạt | Mục 2 của báo cáo này & lệnh `ls -la` / `find` |
| Khởi tạo cấu hình `uv` workspace root (`pyproject.toml`) tối thiểu để kiểm thử và cài đặt `obsei>=1.1.0,<2.0.0` | Đạt | `pyproject.toml`, `uv.lock`, `.venv` với `obsei==1.1.1` |
| Introspect trực tiếp mã nguồn, CLI, cấu hình `obsei.yaml` và cơ chế Encrypted DuckDB của `obsei` thực tế | Đạt | Output của `uv run obsei --help`, `obsei integrations`, `obsei schema`, `obsei/config.py`, `obsei/store/duckdb_store.py`, `obsei/llm/egress.py` |
| Hoàn thiện tài liệu kiến trúc Phase 0 & `ADR-001`..`ADR-008` kèm sơ đồ Mermaid Tiếng Việt | Đạt | 7 tệp trong `docs/architecture/`, 3 tệp trong `docs/design/` (`domain-model.md`, `plugin-system.md`, `engine-abstraction.md`), 8 tệp `docs/decisions/ADR-001..008.md` |
| Tạo `docs/reports/phase-00-report.md` phân loại rõ 5 nhãn trạng thái | Đạt | Tài liệu này (Mục 5) |

---

## 5. Phân Loại Trạng Thái Theo Quy Chuẩn Bắt Buộc

### 1. `Đã triển khai`
- Cấu hình gốc `uv` workspace tại `pyproject.toml` (bao gồm `dev` group, `obsei-probe` group tạm thời cho Phase 0, cấu hình `ruff`, `mypy`, `pytest`) và tệp khóa `uv.lock`.
- Toàn bộ 7 tài liệu kiến trúc Tiếng Việt kèm sơ đồ Mermaid trong `docs/architecture/`:
  - `docs/architecture/tong-quan.md`
  - `docs/architecture/kien-truc-he-thong.md`
  - `docs/architecture/control-plane.md`
  - `docs/architecture/data-plane.md`
  - `docs/architecture/so-do-thanh-phan.md`
  - `docs/architecture/luong-du-lieu.md`
  - `docs/architecture/trien-khai.md`
- 3 tài liệu thiết kế cốt lõi thuộc phạm vi Phase 0 trong `docs/design/`:
  - `docs/design/domain-model.md` (19 thực thể, phân định `ConnectorDefinition` / `Connection` / `ConnectorInstance`, vòng đời Pipeline & Job)
  - `docs/design/plugin-system.md` (đóng gói wheel, `PluginManifest`, vòng đời 8 trạng thái)
  - `docs/design/engine-abstraction.md` (hợp đồng `EngineAdapter`, kết quả introspect `obsei==1.1.1`, thiết kế `ObseiEngineAdapter` & `MockEngineAdapter`)
- Đầy đủ 8 quyết định kiến trúc `docs/decisions/ADR-001-architecture.md` đến `docs/decisions/ADR-008-monorepo-workspace.md`.
- Cập nhật nhật ký quyết định `.agent/state/DECISION_LOG.md` (`DEC-007`..`DEC-009`) và trạng thái `.agent/state/PHASE_TRACKER.md`.

### 2. `Đã kiểm thử`
- Cài đặt thực tế môi trường `uv` (`uv sync --group obsei-probe --group dev` — exit code `0`, 52 gói được cài vào `.venv`, khóa `uv.lock`).
- Kiểm chứng trực tiếp `obsei==1.1.1` qua:
  - `uv run python -c "import obsei ..."` (liệt kê toàn bộ cây tệp `.py` trong `obsei`, inspect `config.py`, `core/*`, `llm/egress.py`, `privacy/pseudonym.py`, `store/duckdb_store.py`, `pipeline.py`, `runner.py`).
  - `uv run obsei --help`, `uv run obsei schema --help`, `uv run obsei doctor --help`, `uv run obsei init --help`, `uv run obsei run --help`, `uv run obsei serve --help`, `uv run obsei integrations`, `uv run obsei schema config`.
- Chạy kiểm tra phân tích tĩnh:
  - `uv run ruff check .` -> `All checks passed!` (exit code `0`).
  - `uv run ruff format --check .` -> `2 files already formatted` (exit code `0`).
- Chạy script kiểm tra cú pháp an toàn Mermaid cho toàn bộ sơ đồ trong `docs/` -> hoàn tất không có lỗi thẻ HTML hay nhãn chứa ngoặc chưa bọc dấu ngoặc kép (exit code `0`).

### 3. `Đang sử dụng mock`
- Không có thành phần mock trong Phase 0 (chỉ mới thiết kế tài liệu cho `MockEngineAdapter` để triển khai tại Phase 3).

### 4. `Chưa triển khai`
- Mã nguồn `packages/uip-core` và Architecture Tests (thuộc Phase 1).
- `packages/uip-plugin-sdk`, `plugins/uip-plugin-builtin-core` và `ConnectorContractTestSuite` (thuộc Phase 2).
- `packages/uip-engine-obsei` (`ObseiEngineAdapter`, `MockEngineAdapter`) (thuộc Phase 3).
- `services/control-plane`, PostgreSQL RLS, Alembic, OIDC + Local JWKS (thuộc Phase 4).
- `services/data-plane`, Outbox Relay, Celery, `RuntimeManager` (thuộc Phase 5).
- Bảo mật nâng cao & Observability (thuộc Phase 6).
- `frontend/` (React + Vite Tiếng Việt) & `packages/uip-sdk` (thuộc Phase 7).
- Dockerfiles, `docker-compose.yml`, CI pipeline & backup/recovery scripts (thuộc Phase 8).

### 5. `Cần hạ tầng bên ngoài`
- **Docker Daemon (`/var/run/docker.sock`):** Trong môi trường sandbox hiện tại, CLI `docker 29.10.0` và `docker compose v5.8.0` có sẵn nhưng daemon không kết nối được (`dial unix /var/run/docker.sock: connect: no such file or directory`). Sẽ cần Docker Daemon thật từ Phase 4/5/8 để kiểm thử container isolation, PostgreSQL, Redis và MinIO.
- **Tải gói từ PyPI:** Sandbox mặc định chặn mạng ra PyPI (`403 Forbidden`), nên bước `uv sync --group obsei-probe --group dev` đã phải chạy một lần với quyền ngoài sandbox để tải các gói vào cache/venv cục bộ. Các lệnh kiểm chứng sau đó đều chạy lại hoàn toàn trong sandbox.

---

## 6. Kết quả Lệnh Kiểm Chứng Thực Tế (Sau Lần Sửa Cuối)

```text
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
2 files already formatted

$ uv run python -c "... Mermaid sanity check ..."
Mermaid sanity check completed.

$ uv run python -c "import obsei, pathlib; ... print('version:', obsei.__version__)"
version: 1.1.1
```

---

## 7. Giả định & Rủi ro Còn Tồn Đọng

1. **Phiên bản Python của `.venv`:** `uv` đã tự chọn `CPython 3.14.7` sẵn có trong cache của `uv` cho `.venv` (Python hệ thống là `3.12.3`). Toàn bộ các gói cài thử bao gồm `obsei==1.1.1` và `duckdb==1.5.6` đều cài đặt và chạy bình thường trên `3.14.7`, tuy nhiên tại Phase 1–8 khi đóng gói Docker image nên ghim rõ Python `3.12` (hoặc `3.11`/`3.12`) để đồng nhất môi trường sản xuất.
2. **Dịch chuyển nhóm `obsei-probe`:** Nhóm `obsei-probe` trong `pyproject.toml` gốc chỉ phục vụ thăm dò ở Phase 0; cần xóa khỏi `pyproject.toml` gốc khi tạo `packages/uip-engine-obsei` ở Phase 3 để đảm bảo `uip-control-plane` và `uip-core` không bao giờ kéo `obsei` vào môi trường cài đặt của mình.
3. **Chưa khởi tạo Git repository:** Workspace hiện chưa phải một Git repository; nếu cần chạy CI/CD hoặc pre-commit hooks sau này cần khởi tạo `git init`.
