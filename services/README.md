# Independently deployable services

Mỗi thư mục service là một Python project và Docker build context độc lập, có
`pyproject.toml`, `uv.lock`, migration, test, API entrypoint và worker entrypoint.

Shared code chỉ nằm trong `packages/contracts` và `packages/platform`; service không
được import namespace hoặc truy cập database của service khác. Ranh giới này được
khóa bởi `tests/architecture/test_service_layout.py`.

## Migration PostgreSQL

Chạy lệnh từ thư mục của từng service với `DATABASE_URL` trỏ đến database riêng của
service đó. Trong ECS, chạy migration bằng one-off task từ cùng image với bản phát
hành, với credential có quyền thay đổi schema. Hoàn thành migration trước khi
rollout API, consumer hoặc outbox publisher. API dùng `create_all` khi `APP_ENV`
là `development` hoặc `test` để hỗ trợ môi trường local hiện có.

### Database mới

```powershell
Set-Location services/booking-service
$env:DATABASE_URL = '<DSN của booking_db>'
uv run --locked alembic upgrade head
uv run --locked alembic current --check-heads
```

Trong container, dùng `python -m alembic` từ `/app`. Migration Booking cài
`btree_gist` trước khi tạo exclusion constraint chống đặt trùng. Nếu môi trường
giới hạn quyền cài extension, nhờ quản trị viên DB cài sẵn vào `booking_db`.

### Database đã có dữ liệu từ bản dùng `create_all`

1. Sao lưu và khôi phục vào database thử nghiệm. Dùng cùng bản PostgreSQL để tạo
   database tham chiếu trống rồi chạy `alembic upgrade <revision_baseline>`.
2. So sánh hai bản `pg_dump --schema-only --no-owner --no-privileges`. Bỏ bảng
   `public.alembic_version` khỏi dump tham chiếu và bỏ dấu `\restrict` / `\unrestrict`
   ngẫu nhiên nếu phiên bản `pg_dump` có thêm các dòng này. Kiểm tra cả constraint,
   index và extension. Với Agent, đối chiếu các bảng LangGraph riêng vì chúng có
   lịch sử migration riêng.
3. Khi schema khớp, chạy `alembic stamp <revision_baseline>` trên bản sao, rồi
   `alembic upgrade head`. So sánh dữ liệu trước và sau, chạy smoke test, sau đó
   diễn tập lại các bước với bản sao mới nhất trước khi áp dụng lên database đích.
   Nếu schema lệch, bổ sung bước chuyển đổi cho schema thực tế trước khi stamp.

| Service | Revision baseline |
| --- | --- |
| Agent | `agent_0001` |
| Booking | `booking_0001` |
| Conversation | `conversation_0001` |
| Identity | `identity_0001` |
| Knowledge | `knowledge_0001` |
| Ticket | `ticket_0001` |

### LangGraph checkpoint của Agent

Sau khi chạy Alembic cho `agent_db`, chạy `python -m app.graph.checkpoints` từ
`agent-service` (hoặc `/app` trong container) trước khi khởi động worker. Dùng
`DATABASE_URL` dạng `postgresql+psycopg://` như cấu hình Agent hiện tại. Lệnh chạy
migration do LangGraph cung cấp và có advisory lock. Worker ở production kiểm
tra phiên bản checkpoint lúc khởi động.

Khi rollback một bản phát hành, ưu tiên quay về image trước nếu tương thích với
schema hiện tại. Downgrade revision baseline sẽ xóa các bảng nghiệp vụ.
