# Chatbot evaluation

Run: `20261002T023202Z-6754fd`

Model configured: `gpt-4.1-mini`. Retrieval: `local`. Mode: `offline_components`.

Ticket/booking dùng SQLite RAM theo từng case. Calendar dùng fixture; không tạo sự kiện bên ngoài. Ca fault dùng lỗi mô phỏng, tách khỏi chất lượng model.

| Suite | Total | Executed | Pass | Fail | Error | Not run | Pass rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| overall | 76 | 24 | 18 | 6 | 0 | 52 | 75.0% |
| conversation | 28 | 18 | 14 | 4 | 0 | 10 | 77.8% |
| faq | 8 | 0 | 0 | 0 | 0 | 8 | N/A |
| fault | 6 | 6 | 4 | 2 | 0 | 0 | 66.7% |
| it | 4 | 0 | 0 | 0 | 0 | 4 | N/A |
| moderation | 6 | 0 | 0 | 0 | 0 | 6 | N/A |
| routing | 24 | 0 | 0 | 0 | 0 | 24 | N/A |

## Cases cần xem lại

- `approval-01` (fail): turn-1:ticket_count, turn-1:db_unchanged
- `approval-02` (fail): turn-1:booking_count, turn-1:db_unchanged
- `approval-03` (fail): turn-3:ticket_count, turn-3:db_unchanged
- `approval-04` (fail): turn-3:booking_count, turn-3:db_unchanged
- `fault-03` (fail): citations_in_range, it_heading, it_step_citations
- `fault-04` (fail): citations_in_range, it_heading, it_step_count, it_step_citations

## Giới hạn cách chấm

Routing chấm exact match các field đã gán nhãn. FAQ chấm citation đúng trang và các fact bằng pattern, chưa chấm toàn bộ tính đúng/sai theo ngữ nghĩa. IT chấm cấu trúc, nguồn và một số dấu hiệu an toàn, chưa đo chất lượng khắc phục trên thiết bị thật. Các ca security-expectation thể hiện yêu cầu mong muốn, có thể thất bại nếu hệ thống chưa thực thi. Đây là bộ synthetic ban đầu, chưa có hội thoại production, chưa đo UI hay tải đồng thời.

Kết quả chi tiết, response và từng check nằm trong `results.json`. Pass rate tính trên case đã chạy, bao gồm case lỗi hạ tầng; không tính case not_run là pass.

## Những phần chưa chạy

Chế độ offline chỉ gọi handler ticket/booking với payload JSON, SQLite RAM và Calendar fixture, cùng các fault test schema/fallback. Chưa chạy LLM, Qdrant, Tavily, moderation thật, graph routing/handoff hay LangSmith. Kết quả này không đại diện chất lượng chatbot end-to-end.
