# Kiến Trúc Triển Khai (Docker Deployment)

> **Trạng thái:** Đã hoàn thiện tài liệu nền tảng tại **Phase 0** (sẽ được hiện thực hóa bằng Dockerfiles và Compose tại **Phase 8**).

## 1. Sơ đồ Triển khai Container (Docker Deployment Diagram)

Hệ thống phân tách các vùng mạng (*network zones*) rõ ràng nhằm giới hạn phạm vi tiếp xúc của từng dịch vụ:

```mermaid
flowchart TD
    User["Người dùng / Ứng dụng Ngoài"] -->|HTTPS / HTTP| Frontend["uip-frontend (Nginx + React Static)"]
    User -->|REST API / SDK| ControlPlane["uip-control-plane (FastAPI - Non-root)"]
    Frontend -->|Proxy /api/v1/*| ControlPlane

    subgraph VungDuLieuNoiBo ["Vùng Mạng Nội Bộ (Internal Backend Network)"]
        ControlPlane -->|Non-superuser + RLS| PG["postgres (PostgreSQL 16 + RLS)"]
        ControlPlane -->|S3 API| MinIO["minio (Lưu Wheel & Artifact)"]
        OutboxRelay["uip-outbox-relay"] -->|Đọc Outbox| PG
        OutboxRelay -->|Đẩy Task| Redis["redis (Celery Broker)"]
        Worker["uip-worker (Celery Worker + RuntimeManager)"] -->|Nhận Task| Redis
        Worker -->|Cập nhật Job State| PG
        Worker -->|Đọc Wheel/Artifact| MinIO
        Worker -->|Docker API qua Allowlist| DockerSock["Docker Daemon / Socket Proxy"]
    end

    subgraph VungThucThiCoLap ["Vùng Thực Thi Cô Lập (Isolated Runtime Egress Network)"]
        DockerSock -->|Khởi chạy Image Digest đã duyệt| ObseiRT["uip-obsei-runtime (Non-root, Read-only FS)"]
        ObseiRT -->|Single-Writer Volume riêng| DuckVol["Volume Dữ liệu Tạm (/var/lib/uip/runtimes/<id>)"]
        ObseiRT -->|Kết nối có kiểm soát SSRF| External["Hệ thống Nguồn & Đích Bên ngoài"]
    end

    subgraph VungGiamSat ["Vùng Quan Sát (Observability Network)"]
        Prom["prometheus"] -->|Scrape Metrics| ControlPlane
        Prom -->|Scrape Metrics| Worker
        OTel["otel-collector"] <-->|Traces| ControlPlane
        OTel <-->|Traces| Worker
    end
```

---

## 2. Phân tách Mạng & Phân quyền Docker Socket

1. **Cách ly tuyệt đối Docker Socket khỏi Control Plane:**
   - Container `uip-control-plane` **không** mount `/var/run/docker.sock` và nằm ở vùng mạng ứng dụng, chỉ nói chuyện với PostgreSQL, Redis/MinIO (khi upload wheel đã duyệt) và OIDC/OTel.
   - Chỉ `uip-worker` (chứa `RuntimeManager`) mới có quyền giao tiếp với Docker Engine (khuyến nghị bọc qua Docker Socket Proxy chỉ mở các endpoint cần thiết cho container lifecycle ở môi trường production).
2. **Hardening Container cho mọi dịch vụ:**
   - Đóng gói multi-stage build, chạy bằng user **non-root**.
   - Bật `read_only: true` cho `uip-obsei-runtime`, chỉ mount `tmpfs` cho `/tmp` và bind volume riêng cho thư mục DuckDB của đúng phiên thực thi đó.
   - Thiết lập giới hạn tài nguyên (`cpus`, `memory`) và `healthcheck` cho toàn bộ container trong `docker-compose.yml`.
3. **Cách ly Mạng Runtime:**
   - `uip-obsei-runtime` nằm trong mạng cô lập riêng (`isolated_runtime_net`), **không** định tuyến được tới PostgreSQL hay Redis nội bộ của Control Plane.
   - Kết nối ra ngoài từ runtime phải tuân thủ cấu hình `OBSEI_EGRESS_MODE` và bộ lọc chống SSRF ở tầng ứng dụng/connector.
4. **Đóng gói Plugin trong Runtime Image:**
   - Không tạo 1 Docker image cho mỗi connector riêng lẻ. Các plugin đã qua trạng thái `APPROVED` được đóng gói thành một hoặc một nhóm **immutable runtime image** (`uip-obsei-runtime:<version>@sha256:...`) giúp khởi tạo nhanh và kiểm soát bảo mật tập trung.

---

## 3. Lộ trình Mở rộng lên Kubernetes (Tương lai)

Mặc dù Phase 0–8 sử dụng **Docker Compose** (đúng theo phạm vi Non-goals không bắt buộc Kubernetes ở giai đoạn đầu), kiến trúc vẫn giữ ranh giới sạch để dễ dàng chuyển đổi sau này:

- `RuntimeManager` được định nghĩa đằng sau một interface trừu tượng (`launch_runtime`, `inspect_runtime`, `collect_logs`, `terminate_runtime`).
- Khi cần mở rộng lên Kubernetes, chỉ cần triển khai một adapter mới (`KubernetesRuntimeManager` tạo Pod/Job K8s với SecurityContext non-root và PVC/emptyDir riêng cho DuckDB) mà **không cần sửa** `uip-core`, Control Plane API, `PipelineDefinition` hay các Plugin Connector hiện có.
