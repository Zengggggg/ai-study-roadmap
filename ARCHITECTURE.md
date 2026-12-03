# Kiến trúc microservice

Ứng dụng gồm API Gateway, React frontend và sáu Python service có thể build, deploy,
scale độc lập. Mỗi service sở hữu database credential, ORM, repository, migration,
dependency lock, API và worker của mình.

```text
frontend/                     React + Vite
gateway/                      Nginx edge + FastAPI API Gateway
services/
  identity-service/           user, role, JWT, Google OAuth, Calendar credential
  conversation-service/       conversation, message, run, approval, SSE replay
  agent-service/              LangGraph, checkpoint, LLM, tools, evaluation
  ticket-service/             ticket lifecycle and audit boundary
  booking-service/            reservation, availability, Google Calendar sync
  knowledge-service/          MinIO ingestion, PDF/OCR, Qdrant retrieval
packages/
  contracts/                  versioned integration envelopes
  platform/                   transport, request context and database primitives
infrastructure/               RabbitMQ, PostgreSQL, MinIO and provider configuration
tests/architecture/           ownership and dependency-boundary tests
compose.yaml
```

## Luồng chính

Chat đi từ Gateway đến Conversation. Conversation commit message, run và outbox
trong một transaction; RabbitMQ chuyển command cho Agent. Agent dùng LangGraph với
PostgreSQL checkpointer, gọi Knowledge bằng HTTP và phát command Ticket/Booking sau
phê duyệt. Event kết quả quay lại Conversation và được replay qua SSE từ PostgreSQL.

Knowledge lưu tài liệu gốc trong MinIO, parse PDF/OCR trong worker, chunk và index
theo tenant vào Qdrant. Booking sở hữu Google Calendar adapter; Identity chỉ giữ và
refresh credential được mã hóa.

## Nguyên tắc phụ thuộc

- Service không import source, ORM hay repository của service khác.
- Giao tiếp đồng bộ đi qua HTTP nội bộ có service token; tác vụ dài dùng RabbitMQ.
- `packages/` chỉ chứa contract và kỹ thuật dùng chung, không chứa business model.
- Browser chỉ truy cập Gateway; internal API và hạ tầng không publish port.
- Inbox/outbox bảo đảm at-least-once và chống xử lý trùng theo message ID.
- PostgreSQL là nguồn bền vững; Redis không giữ trạng thái nghiệp vụ duy nhất.
- API Gateway dùng Redis cho fixed-window rate limiting theo session hoặc địa chỉ IP.
- Knowledge Service cache kết quả tìm kiếm theo tenant với TTL và xóa cache sau khi ingest thành công.

## Phát triển và kiểm thử

Mỗi service dùng môi trường riêng:

```powershell
cd services/agent-service
uv sync --extra dev
uv run pytest
uv run ruff check app tests
```

Chạy đầy đủ hệ thống từ repository root:

```powershell
Copy-Item .env.example .env
docker compose --profile workers up --build
```
