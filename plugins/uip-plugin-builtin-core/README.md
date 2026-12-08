# Bộ Plugin Đầu Nối Lõi (`uip-plugin-builtin-core`)

Gói plugin chuẩn đóng gói dạng Python Wheel (`.whl`) và đăng ký qua entry point nhóm `uip.plugins` cho nền tảng **Universal Integration Platform (UIP)**.

## Danh sách Đầu nối Cung cấp

### Đầu nối Nguồn (`SOURCE`)
1. `csv-source`: Đọc tệp CSV theo lô với phân trang `offset`/`limit`, con trỏ tăng dần và bảo vệ chống Path Traversal.
2. `json-source`: Đọc tệp JSON mảng hoặc JSON Lines (`.jsonl`) kèm con trỏ theo dòng và bảo vệ chống Path Traversal.
3. `rest-api-source`: Thu thập dữ liệu từ REST API JSON qua `httpx`, hỗ trợ phân trang, xác thực từ `secrets` và bảo vệ chống SSRF.
4. `sql-source`: Truy vấn bảng SQLite (`sqlite3`) với định danh bảng/cột an toàn và truy vấn tham số hóa, hỗ trợ con trỏ tăng dần.

### Đầu nối Đích (`SINK`)
5. `jsonl-sink`: Ghi lô `IntegrationRecord` ra tệp JSONL với bảo vệ chống Path Traversal và chống ghi trùng qua `idempotency_key`.
6. `webhook-sink`: Gửi sự kiện HTTP POST qua `httpx` kèm header `Idempotency-Key`, xác thực từ `secrets` và bảo vệ chống SSRF.
7. `sql-sink`: Ghi lô `IntegrationRecord` vào bảng SQLite bằng câu lệnh tham số hóa và bảng theo dõi chống ghi trùng `idempotency_key`.
