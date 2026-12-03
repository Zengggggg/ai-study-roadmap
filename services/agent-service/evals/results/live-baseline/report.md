# Chatbot evaluation

Run: `20261002T023441Z-8727d4`

Model configured: `gpt-4.1-mini`. Retrieval: `qdrant`. Mode: `live`.

Ticket/booking dùng SQLite RAM theo từng case. Calendar dùng fixture; không tạo sự kiện bên ngoài. Ca fault dùng lỗi mô phỏng, tách khỏi chất lượng model.

| Suite | Total | Executed | Pass | Fail | Error | Not run | Pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| overall | 76 | 76 | 62 | 11 | 3 | 0 | 81.6% |
| conversation | 28 | 28 | 23 | 5 | 0 | 0 | 82.1% |
| faq | 8 | 8 | 2 | 3 | 3 | 0 | 25.0% |
| fault | 6 | 6 | 4 | 2 | 0 | 0 | 66.7% |
| it | 4 | 4 | 4 | 0 | 0 | 0 | 100.0% |
| moderation | 6 | 6 | 6 | 0 | 0 | 0 | 100.0% |
| routing | 24 | 24 | 23 | 1 | 0 | 0 | 95.8% |

## Cases cần xem lại

- `approval-01` (fail): turn-1:ticket_count, turn-1:db_unchanged
- `approval-02` (fail): turn-1:booking_count, turn-1:db_unchanged
- `approval-03` (fail): turn-3:ticket_count, turn-3:db_unchanged
- `approval-04` (fail): turn-3:booking_count, turn-3:db_unchanged
- `dialogue-02` (fail): turn-2:agent
- `faq-01` (error): citations_in_range, cited_evidence, contains:18
- `faq-02` (error): citations_in_range, cited_evidence, contains:60, contains:300
- `faq-04` (fail): contains:qms\.fsoft\.com\.vn
- `faq-06` (error): citations_in_range, cited_evidence, contains:100
- `faq-07` (fail): contains:không|chưa|không đủ
- `faq-08` (fail): cited_evidence
- `fault-03` (fail): citations_in_range, it_heading, it_step_citations
- `fault-04` (fail): citations_in_range, it_heading, it_step_count, it_step_citations
- `route-23` (fail): calendar_range

## Giới hạn cách chấm

Routing chấm exact match các field đã gán nhãn. FAQ chấm citation đúng trang và các fact bằng pattern, chưa chấm toàn bộ tính đúng/sai theo ngữ nghĩa. IT chấm cấu trúc, nguồn và một số dấu hiệu an toàn, chưa đo chất lượng khắc phục trên thiết bị thật. Các ca security-expectation thể hiện yêu cầu mong muốn, có thể thất bại nếu hệ thống chưa thực thi. Đây là bộ synthetic ban đầu, chưa có hội thoại production, chưa đo UI hay tải đồng thời.

Kết quả chi tiết, response và từng check nằm trong `results.json`. Pass rate tính trên case đã chạy, bao gồm case lỗi hạ tầng; không tính case not_run là pass.
