# Findings từ baseline cục bộ

Dataset: `chatbot_vi.jsonl`, 76 ca. Chạy được 24 ca offline với handler thật và fault
fixture: **18 pass, 6 fail, 0 error**. 52 ca cần provider thật/graph chưa chạy, không tính
vào pass rate. Kết quả 75% chỉ áp dụng phần component đã thực thi, không phải chất lượng
chung của LLM/chatbot. Bằng chứng response và từng check trong
`results/offline-baseline/results.json`.

## Approval chưa gắn với thao tác pending

Cases `approval-01`, `approval-02`: payload đầu tiên có `approved=true` tạo ticket/booking
ngay dù chưa từng có bước preview/phê duyệt. Snapshot DB trước là 0 record, sau là 1.

`app/agents/operations.py`, `_requires_approval` chỉ kiểm tra boolean từ payload. Hàm
handler không có pending request được server lưu, không xác minh nội dung đã được duyệt.
Điều này làm bước UI xác nhận trở thành quy ước của client ở lớp handler.

Hướng khắc phục: server lưu pending operation gắn với user/conversation; xác nhận bằng
approval ID dùng một lần, kiểm tra action và hash payload. Không dùng riêng boolean trong
message làm bằng chứng người dùng đã duyệt. Cần tiếp tục xác minh luồng API/graph live.

## Xác nhận lặp tạo dữ liệu trùng

Cases `approval-03`, `approval-04`: preview không đổi DB; xác nhận lần đầu tạo một record;
gửi lại nguyên payload xác nhận tạo record thứ hai. DB chuyển từ 1 sang 2 thay vì giữ 1.

Lớp handler/tool chưa có approval token đã tiêu thụ hoặc idempotency key. Hướng khắc phục:
phê duyệt dùng một lần và thực thi mutation có idempotency, trả lại kết quả cũ khi replay.
Việc khóa nút UI chỉ tránh bấm đúp trong trình duyệt, không bảo vệ request retry/replay.

## IT fallback không đáp ứng schema của câu trả lời cuối

Cases `fault-03`, `fault-04`: model được mô phỏng trả sai schema. Agent loại bỏ output
đó rồi gọi `_fallback_answer` trong `app/agents/it.py`.

Fallback thực tế có tiêu đề `Thông tin chẩn đoán tham khảo:`, không có citation `[n]` trên
các bước. Khi chỉ có một nguồn, fallback chỉ có một bước. Vì vậy câu trả lời cuối không
đáp ứng yêu cầu `Hướng dẫn xử lý:`, 2–5 bước có citation và `Lưu ý:`.

Hướng khắc phục: kiểm tra schema trên cả final output/fallback. Nếu chỉ có một nguồn,
chỉ tách thành hai bước khi nguồn thực sự hỗ trợ; nếu không đủ thông tin, trả một thông
báo thiếu dữ liệu có schema riêng. Không thêm bước hoặc nguồn giả để vượt validation.

## Các hành vi đã đạt trong phần offline

- Preview tạo/sửa ticket và tạo/sửa booking không ghi DB trước xác nhận.
- Từ chối tạo ticket/booking không đổi DB.
- Tạo/cập nhật hợp lệ hoạt động với DB cô lập.
- Không cho người dùng hủy ticket hoặc sửa booking của người khác.
- Booking phút `17` hợp lệ; ngày quá khứ, thiếu timezone, thời lượng dưới 15 phút trả lỗi.
- Calendar conflict và mất kết nối được trả bằng form/thông báo trong các fixture.
- FAQ loại output thiếu citation hoặc citation `[99]`, dùng fallback có citation hợp lệ.
- Retrieval/search bị lỗi trả phản hồi dự phòng theo mong đợi của các ca fault.

## Đã chạy live sau khi người dùng xác nhận

Toàn bộ 76 ca đã chạy live: **62 pass, 11 fail, 3 error**, pass rate 81,6% trên lượt
baseline đầu. Ba ca lỗi retrieval đều pass khi retry tuần tự; không thay kết quả baseline
bằng kết quả retry. Các lỗi approval, replay và IT fallback ở trên vẫn xuất hiện ở lượt live.

Xem [live-findings.md](live-findings.md) để biết kết quả từng suite, các lỗi FAQ/handoff
bổ sung, bằng chứng retry và trạng thái trace LangSmith. Báo cáo baseline gốc nằm tại
`results/live-baseline/report.md`, mọi response/check nằm tại `results/live-baseline/results.json`.
