# Thiết Kế Bảo Mật Tổng Thể (Security Design)

> **Trạng thái:** Khung khởi tạo (Sẽ được điền chi tiết tại **Phase 6**).

## 1. Xác thực OIDC (JWT/JWKS), API Keys & Local Dev JWKS Issuer
<!-- Chuẩn hóa pipeline xác thực dùng chung cho dev và prod -->

## 2. Quản lý Secrets (`SecretProvider` & `SecretReference`)
<!-- Chống rò rỉ trong logs, API responses, Docker images và mã nguồn -->

## 3. Phòng chống SSRF, Path Traversal & Ràng buộc Mạng
<!-- Kiểm tra URL connector, chặn metadata IP/RFC1918, kiểm tra đường dẫn file -->

## 4. Danh mục Kiểm soát Bảo mật (18 hạng mục)
<!-- Đối chiếu chi tiết từng yêu cầu bảo mật ở Part 17 -->
