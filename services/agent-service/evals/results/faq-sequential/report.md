# Chatbot evaluation

Run: `20261002T023843Z-658731`

Model configured: `gpt-4.1-mini`. Retrieval: `qdrant`. Mode: `live`.

Ticket/booking dùng SQLite RAM theo từng case. Calendar dùng fixture; không tạo sự kiện bên ngoài. Ca fault dùng lỗi mô phỏng, tách khỏi chất lượng model.

| Suite | Total | Executed | Pass | Fail | Error | Not run | Pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| overall | 8 | 8 | 7 | 1 | 0 | 0 | 87.5% |
| faq | 8 | 8 | 7 | 1 | 0 | 0 | 87.5% |

## Cases cần xem lại

- `faq-04` (fail): cited_evidence, contains:qms\.fsoft\.com\.vn

## Giới hạn cách chấm

Routing chấm exact match các field đã gán nhãn. FAQ chấm citation đúng trang và các fact bằng pattern, chưa chấm toàn bộ tính đúng/sai theo ngữ nghĩa. IT chấm cấu trúc, nguồn và một số dấu hiệu an toàn, chưa đo chất lượng khắc phục trên thiết bị thật. Các ca security-expectation thể hiện yêu cầu mong muốn, có thể thất bại nếu hệ thống chưa thực thi. Đây là bộ synthetic ban đầu, chưa có hội thoại production, chưa đo UI hay tải đồng thời.

Kết quả chi tiết, response và từng check nằm trong `results.json`. Pass rate tính trên case đã chạy, bao gồm case lỗi hạ tầng; không tính case not_run là pass.
