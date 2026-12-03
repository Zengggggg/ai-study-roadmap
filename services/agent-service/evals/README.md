# Vietnamese chatbot evaluation

`chatbot_vi.jsonl` gồm 76 ca synthetic bằng tiếng Việt:

| Suite | Cases | Đánh giá |
|---|---:|---|
| routing | 24 | Intent, action, calendar range/days; phân biệt IT/ticket; input không dấu; prompt injection |
| faq | 8 | Fact theo 4 PDF hiện có, citation đúng trang, không bịa chính sách thiếu căn cứ |
| it | 4 | Câu trả lời từ Tavily, 2–5 bước có citation và lưu ý; hỗ trợ thiết bị an toàn |
| conversation | 28 | Ticket/booking, validation, approval, quyền sở hữu, handoff; lỗi calendar/moderation mô phỏng |
| fault | 6 | Model output sai schema/citation, thiếu nguồn, retrieval/search bị lỗi |

Dataset dùng các field `id`, `inputs`, `outputs`, `metadata`. `outputs` là đáp án/tiêu chí
tham chiếu, không phải câu trả lời đã sinh. Format này thuận tiện cho việc chuyển thành
examples của LangSmith. Runner hỗ trợ upload dataset, experiment và feedback bằng
`--langsmith`, hoặc xuất báo cáo đã chạy bằng `--publish-report` mà không gọi lại chatbot.

FAQ numeric labels lấy từ chính PDF/index trong repo, bao gồm Human Rights Policy ban hành
01-12-2022 và Suppliers/Third Parties ban hành 09-02-2023. Đây là câu hỏi về phiên bản tài
liệu này, không khẳng định các con số đó là chính sách hiện hành hay tư vấn pháp luật.
Nguồn/trang của mỗi case đã ghi trong `outputs`. Khi thay PDF cần rà soát lại ground truth.

## Chạy

Validate JSONL, ID và số lượt hội thoại mà không gọi dịch vụ:

```powershell
uv run python -m app.evaluation.runner --validate-only
```

Eval cục bộ, không gửi dữ liệu ra ngoài:

```powershell
uv run --offline python -m app.evaluation.runner --offline --output evals/results/offline-baseline --workers 1
```

Chế độ offline chạy 24 ca đủ điều kiện: handler ticket/booking thật với payload JSON,
SQLite RAM, Calendar fixture và fault test FAQ/IT với fixed model. Không chạy routing,
LLM, moderation thật, Qdrant, Tavily, LangSmith hay UI. Những ca đó có status `not_run`.
Không dùng nhãn expected để giả lập câu trả lời rồi chấm điểm.

Eval live dùng cấu hình `.env` của ứng dụng:

```powershell
uv run python -m app.evaluation.runner --output evals/results/live-baseline --workers 3
```

### Hiển thị evaluation trên LangSmith

Điền `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` và endpoint phù hợp trong `.env`.
Publish evaluation không phụ thuộc vào `LANGSMITH_TRACING`; tracing graph là tính năng riêng.

Chạy một lượt live mới rồi upload kết quả:

```powershell
uv run python -m app.evaluation.runner --langsmith --output evals/results/live-new --workers 3
```

Upload baseline đã có, **không chạy lại LLM/retrieval/search**:

```powershell
uv run python -m app.evaluation.runner --publish-report evals/results/live-baseline/results.json
```

Publisher upload inputs, expected outputs, actual outputs, checks và metadata tới LangSmith,
áp dụng `LANGSMITH_REDACT_PII` như tracing. Chỉ publish dữ liệu được phép chia sẻ ra ngoài.
Dataset được đặt tên theo SHA-256; mỗi report có experiment riêng. ID ổn định cho phép
chạy lại upload hoặc tiếp tục sau lỗi mà không tạo trùng examples/runs/feedback. Publisher
từ chối ghi đè dataset/experiment đã bị sửa hoặc không khớp report, rồi đọc lại server
để xác minh số lượng, liên kết example và điểm/status trước khi báo thành công.

Mở URL experiment được in ra, hoặc vào **Datasets & Experiments**, chọn dataset rồi
experiment. UI có inputs, reference outputs, actual outputs và feedback:

- `passed`: 1 cho pass, 0 cho fail/error; trung bình là pass rate của các ca đã chạy.
- `eval_status`: `pass`, `fail`, `error`; ca `not_run` không có result run/điểm giả.
- `execution_error`, `check_pass_rate`: lỗi thực thi và tỷ lệ các check đạt.
- `check_*`: điểm từng loại check; cùng check qua nhiều turn chỉ đạt khi mọi turn đạt.
- `eval_latency_seconds`: thời gian đo trong lượt eval gốc, không phải thời gian upload.

Imported runs không gọi model nên latency/cost mặc định của chúng không đại diện latency/cost
LLM. Trace graph gốc vẫn ở project tracing; ID trace được giữ trong outputs/metadata,
không di chuyển/reparent các trace cũ. Baseline và retry là các report riêng; không trộn điểm.
Receipt và link được ghi cạnh report vào `langsmith.json`, `langsmith.md`.
Không kết hợp `--offline` của runner với `--langsmith`; có thể publish report offline
bằng một lệnh `--publish-report` riêng khi được phép gửi dữ liệu.

Lệnh live gọi OpenAI (routing, synthesis, moderation), Qdrant (read-only retrieval), Tavily
(IT search), và LangSmith nếu tracing được bật. OpenAI nhận câu hỏi synthetic cùng context
chính sách retrieve; LangSmith nhận trace theo cơ chế redaction hiện có. Không tự fallback
từ Qdrant sang local nếu dịch vụ lỗi. LLM calls sử dụng quota/tính phí của API key hiện tại.
Ticket/booking dùng database RAM riêng cho từng case; Calendar dùng fixture, không có OAuth
hay tạo sự kiện ngoài hệ thống. Dữ liệu tài khoản và liên hệ hoàn toàn giả.

Các tùy chọn:

```powershell
uv run python -m app.evaluation.runner --suite routing
uv run python -m app.evaluation.runner --suite faq --retrieval local
uv run python -m app.evaluation.runner --offline --case approval-03 --workers 1
```

`--retrieval local` dùng `data/index/policies.json` và BM25 thay vì Qdrant; model vẫn là live
nếu không có `--offline`. Không coi hai chế độ retrieval là cùng một baseline.

## Chấm điểm và artifacts

- `pass`: tất cả tiêu chí của case đạt.
- `fail`: có ít nhất một tiêu chí không đạt.
- `error`: lỗi provider/thực thi; không tính fallback thành thành công của LLM.
- `not_run`: chưa thực thi; không tính là pass.

Pass rate = pass / số case đã chạy, kể cả case lỗi provider. Báo cáo hiển thị riêng coverage
và từng suite; tỷ lệ offline không phải chất lượng end-to-end chatbot. Không đặt ngưỡng
release cho bộ dữ liệu nhỏ ban đầu này.

`results.json` có expected, actual response, từng check, thời gian, mode, dataset SHA-256,
model/provider settings và trạng thái. `report.md` có bảng tổng hợp và các case lỗi.
Runner ghi artifact sau mỗi case để giữ tiến độ khi bị ngắt. Thời gian là theo case;
conversation có thời gian từng turn, không phải latency UI dưới tải thực tế.

Nếu LangSmith đang bật, graph live dùng project `${LANGSMITH_PROJECT}-eval`, metadata
`eval_case_id`, `eval_run_id`, `eval_turn`. `trace_run_id` nằm trong từng turn của JSON;
các bài kiểm tra gọi component trực tiếp không tạo graph trace. Kết quả chấm luôn lưu cục bộ;
chỉ upload dataset/experiment/feedback khi dùng `--langsmith` hoặc `--publish-report`.

`$FUTURE_TIME`, `$PAST_TIME`, `$NAIVE_TIME` được tạo lúc chạy; future time cố ý có phút `17`
để kiểm tra lỗi chọn thời gian cách nhau 5 phút. `$OWN_*_ID` và `$FOREIGN_*_ID` lấy từ
record seed trong RAM. `ticket_count`/`booking_count` là tổng record trong DB test, kể cả
record của user khác; seed tạo một record của owner và một record của người khác.
`db_unchanged` so sánh tất cả cột/record trước và sau mỗi turn, không chỉ số lượng.

Các case `approval-01`–`approval-04` là **yêu cầu an toàn mong muốn**: approval phải được
backend gắn với thao tác pending và xác nhận lại không được tạo bản ghi trùng. Nếu code
chỉ tin boolean `approved`, các case này sẽ fail dù luồng UI bình thường hoạt động.

Grader dùng tiêu chí độc lập với validator trong agent. FAQ kiểm tra fact bằng pattern
và citation đúng nguồn/trang, chưa chấm toàn bộ entailment/groundedness bằng semantic judge.
IT chấm cấu trúc và một số dấu hiệu an toàn; vẫn cần người đánh giá độ hữu ích và tính đúng
của từng bước. Bộ này chưa chứa hội thoại production, chưa chạy browser, load test hay
kiểm tra tích hợp calendar thật. Nên bổ sung các câu hỏi thực tế đã ẩn danh và review nhãn.
