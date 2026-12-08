# PROMPT GIAO VIỆC: PHASE 8 – ĐÓNG GÓI DOCKER, HARDENING & CI/CD

**Điều kiện tiên quyết:** Phase 7 phải ở trạng thái `APPROVED` trong `.agent/state/PHASE_TRACKER.md`.

Hãy thực hiện **PHASE 8** theo `.agent/specs/UIP_MASTER_SPEC.md` (Part 19, Part 20.5, Part 26):

## Phạm vi triển khai
1. Hoàn thiện các Dockerfile đa tầng, non-root, versioned cho: `uip-control-plane`, `uip-frontend`, `uip-worker`, `uip-obsei-runtime` (đóng gói các plugin đã phê duyệt vào runtime image theo nhóm tương thích, không tạo 1 image/connector).
2. Hoàn thiện `deploy/docker-compose.yml` (và profiles tối giản cho dev) gồm Control Plane, Frontend, PostgreSQL, Redis, MinIO, Worker/Runtime Manager, Obsei Runtime, Prometheus — đầy đủ healthchecks, startup dependencies, resource limits, persistent volumes, non-superuser DB init scripts.
3. Viết kịch bản Migration (Alembic), Backup & Recovery cho PostgreSQL và Obsei DuckDB runtime volumes, và cấu hình Production hardened.
4. Thiết lập CI Pipeline (`.github/workflows/ci.yml` hoặc tương đương) chạy: `ruff`, `mypy`/`pyright`, `pytest` (unit + contract + architecture + security), frontend build/tests, dependency/security scanning (`pip-audit`, Trivy/tương đương).
5. Kiểm chứng dựng sạch hệ thống và đối chiếu toàn bộ **23 Tiêu chí Thành công (Final Success Criteria)** trong Part 26; cập nhật `docs/operations/*`; lập `docs/reports/phase-08-report.md`; cập nhật `PHASE_TRACKER.md` -> `AWAITING_REVIEW`.
