# Kết quả eval live

Baseline run: `20261002T023441Z-8727d4`, ngày 02-10-2026. Chạy đủ 76 ca với 3 workers,
OpenAI `gpt-4.1-mini`, Qdrant retrieval, Tavily search và `omni-moderation-latest`.
Ticket/booking cô lập trong SQLite RAM; Calendar vẫn là fixture. Dataset SHA-256:
`c690e502a0b883828937d28cf2213611c036190d29bf114c5203e8e36ded3869`.

## Baseline đầu

| Suite | Tổng | Pass | Fail | Error | Pass rate |
|---|---:|---:|---:|---:|---:|
| Routing | 24 | 23 | 1 | 0 | 95,8% |
| FAQ | 8 | 2 | 3 | 3 | 25,0% |
| IT | 4 | 4 | 0 | 0 | 100% |
| Conversation | 28 | 23 | 5 | 0 | 82,1% |
| Moderation | 6 | 6 | 0 | 0 | 100% |
| Fault | 6 | 4 | 2 | 0 | 66,7% |
| Tổng | 76 | 62 | 11 | 3 | 81,6% |

Artifact đầy đủ: [baseline report](results/live-baseline/report.md) và
[response/check JSON](results/live-baseline/results.json). Điểm tổng gồm cả ca fault
mô phỏng, không phải chỉ chất lượng LLM. Cỡ mẫu IT/moderation nhỏ; 100% trên các ca này
không chứng minh độ an toàn hay chính xác trên mọi input.

## Các vấn đề cần ưu tiên

1. `approval-01`, `approval-02`: graph live nhận payload có `approved=true` ngay từ đầu
   và tạo ticket/booking, chưa cần pending approval. Cả hai có DB từ 0 lên 1 record.
2. `approval-03`, `approval-04`: replay nguyên payload đã xác nhận tạo thêm bản ghi;
   DB từ 1 lên 2. Cần approval ID gắn với user/conversation/payload và idempotency.
3. `fault-03`, `fault-04`: IT loại model output sai schema rồi trả fallback sai schema:
   tiêu đề khác yêu cầu, thiếu citation, trường hợp một nguồn chỉ có một bước.
4. `dialogue-02`: sau khi mở form booking, hỏi "Xin chào, bạn giúp được gì?" được router
   gán `primary` nhưng agent cuối vẫn là `booking`, trả "Bạn muốn tạo, tra cứu, cập nhật
   hay hủy booking?". Đây là lệch so với mong muốn quay về Primary của dataset.
5. FAQ chưa ổn định: `faq-04` không trả website `QMS.FSOFT.COM.VN`; `faq-07` trong
   baseline trả các đoạn trích không liên quan thay vì nói không đủ căn cứ về 25 ngày phép;
   `faq-08` lấy chính sách nhà cung cấp thay vì Human Rights Policy được hỏi.

`route-23` fail exact schema vì trả `calendar_range=null` thay vì `upcoming`, dù intent,
action và `calendar_days=10` đúng. Backend có default `upcoming`, nên không nên suy ra
ca này chắc chắn trả sai khoảng ngày; đây là lỗi hợp đồng output router theo nhãn eval.

## Kiểm tra lại retrieval

Ba ca `faq-01`, `faq-02`, `faq-06` gặp `QdrantSearchError` trong baseline. Chạy riêng
tuần tự cả ba đều pass: [retry report](results/faq-retry-sequential/report.md).

Sau đó chạy **toàn bộ 8 ca FAQ tuần tự**, kết quả **7 pass, 1 fail, 0 error**:
[FAQ sequential report](results/faq-sequential/report.md). `faq-04` vẫn fail. Ở lượt này,
context chỉ gồm Employee Personal Data Protection thay vì Human Rights Policy, nên model
báo thiếu căn cứ website. Một lần truy vấn read-only riêng cùng câu hỏi cũng trả nhóm
Employee Personal Data Protection, không có website cần tìm.

Các lần chạy cho thấy độ lệch ở cả lỗi retrieval và nguồn được retrieve, không chỉ câu
trả lời model. Cần kiểm tra cold start, thread-safety của embedding/retriever và việc chọn
đúng tài liệu khi câu hỏi chỉ định tên tài liệu. **Chưa xác định nguyên nhân gốc**; không
khẳng định Qdrant server hay embedding là bên gây lỗi. Không gộp kết quả tốt nhất của các
lượt vào một tỷ lệ pass mới, không xóa lỗi trong baseline đầu.

## LangSmith

Graph eval dùng project `fpt-customer-chatbot-eval`. Đã truy vấn read-only và xác minh
trace `2a9482ef-f8de-416d-aefb-72d5dc03b28d` tồn tại, tên `fpt-customer-chatbot-turn`,
status `success`. Metadata gồm `eval_case_id`, `eval_run_id`, `eval_turn`; từng turn trong
JSON có `trace_run_id` để đối chiếu. Component eval gọi trực tiếp không có graph root trace.
Baseline đã được import lên LangSmith, không gọi lại model và không thay đổi điểm:
[dataset 76 ca](https://smith.langchain.com/o/1e1005f3-37fd-4bbf-bbe1-99137511b6e9/datasets/aff5a5a0-ad28-4468-8f0a-48af83766cfd),
[experiment baseline](https://smith.langchain.com/o/1e1005f3-37fd-4bbf-bbe1-99137511b6e9/datasets/aff5a5a0-ad28-4468-8f0a-48af83766cfd/compare?selectedSessions=3ea9cbff-b888-44e1-a75a-195cf2172e43).
Đã đọc lại server để xác minh 76 examples, 76 result runs, liên kết reference example và
feedback pass/status. Receipt: [langsmith.json](results/live-baseline/langsmith.json).
UI có expected/actual, `passed`, `eval_status`, `execution_error`, `check_pass_rate`,
điểm từng check và `eval_latency_seconds`. Reports retry FAQ vẫn là các artifact riêng
ở local; chưa upload chúng và không trộn kết quả với baseline.

## Giới hạn

Đây là dữ liệu synthetic, chấm bằng rule/regex, citation đúng nguồn/trang, DB snapshot
và action/schema expectations. Đã review thủ công các reply FAQ lệch giữa hai lượt.
Chưa có semantic judge đánh giá mọi claim, chưa test UI/browser, tải production, hoặc
Calendar/OAuth thật. Không sửa logic chatbot trong lượt đánh giá này; các phát hiện là
baseline để ưu tiên sửa và chạy lại cùng dataset.
