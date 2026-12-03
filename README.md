# FPT Customer Chatbot - Multi-Agent

Runtime Python nằm hoàn toàn trong `services/*` và `gateway/app`; mỗi service có
dependency lock, database ownership, API, worker và Docker image riêng.

Ứng dụng chạy theo kiến trúc microservice: Gateway, Identity, Conversation,
Agent, Ticket, Booking và Knowledge. React + Vite được giữ nguyên.

RabbitMQ chuyển command/event bất đồng bộ, PostgreSQL lưu trạng thái bền vững,
Redis giới hạn tốc độ tại API Gateway và cache kết quả knowledge search có thể tái tạo;
Qdrant phục vụ retrieval và MinIO chứa tài
liệu gốc. Xem [kiến trúc microservice](docs/architecture/microservices.md).

## Chạy nhanh bằng Docker

```powershell
Copy-Item .env.example .env
# Sinh giá trị độc lập cho tất cả secret còn trống trong .env.
docker compose --profile workers up --build
```

- Giao diện: `http://localhost:3000`
- OpenAPI: `http://localhost:3000/docs`
- Gateway liveness: `http://localhost:3000/health/live`

Chỉ cổng Gateway `3000` được publish. PostgreSQL, RabbitMQ, Redis, Qdrant và
object storage chỉ ở private Docker network.

## Phát triển local

Một service, ví dụ Ticket:

```powershell
cd services/ticket-service
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Frontend (terminal khác):

```powershell
cd frontend
npm install
npm run dev
```

Để chạy đầy đủ luồng liên-service tại local, dùng Docker Compose từ repository root.

## Kiểm thử và build

```powershell
uv run --project services/agent-service --extra dev pytest
uv run --project services/agent-service ruff check app tests
uv run --project services/knowledge-service --extra dev pytest

cd frontend
npm ci
npm run build
```

## Chức năng chính

- Điều phối FAQ, IT, ticket và booking bằng LangGraph.
- Streaming phản hồi qua Server-Sent Events (SSE).
- RAG từ tài liệu PDF với Qdrant và OCR fallback.
- Đăng nhập mật khẩu/Google, session cookie và phân quyền admin.
- Tích hợp Google Calendar, Tavily, LangSmith và PostgreSQL.
- Idempotency, conversation lease và checkpoint bền vững.
- Transactional outbox, RabbitMQ publisher confirm và inbox dedup.
- Conversation `202 Accepted`, run snapshot và SSE replay theo `Last-Event-ID`.
- Tenant-scoped ticket/booking/knowledge và ràng buộc chống booking trùng slot.

## Cấu hình

Không commit `.env` hoặc secret. File mẫu dùng chung:

- [`.env.example`](.env.example): dùng khi chạy Docker Compose từ root.

Các biến quan trọng gồm `DATABASE_URL`, `RABBITMQ_URL`, `REDIS_URL`,
`OPENAI_API_KEY`, `QDRANT_URL`,
`QDRANT_API_KEY`, thông tin Google OAuth và `LANGSMITH_API_KEY`.

## Dữ liệu và công cụ

- `data/raw/`: tài liệu nguồn.
- `data/index/`: index local fallback.
- `services/agent-service/evals/`: dataset và báo cáo evaluation.
- `services/knowledge-service/app/ingestion/cli.py`: CLI lập chỉ mục tài liệu.

Ví dụ lập chỉ mục:

```powershell
uv run --project services/knowledge-service knowledge-index `
  --source data/raw --tenant-id 00000000-0000-0000-0000-000000000001
```

Tài liệu kỹ thuật và sơ đồ lịch sử nằm trong `docs/`. Thiết kế yêu cầu ban đầu
được lưu tại `FPT_Customer_Chatbot_Multi_Agent_Spec.md`.

## Contract và vận hành

Xem hướng dẫn triển khai ECS với [GitHub Actions](ci/github.md) hoặc
[GitLab CI/CD](ci/README.md) để cấu hình staging và production.

- AsyncAPI: `packages/contracts/asyncapi.yaml`.
- Message envelope JSON Schema: `packages/contracts/schemas/`.
- RabbitMQ topology: `infrastructure/rabbitmq/definitions.json`.
- Service entrypoint/DB ownership: `services/*/service.toml`.
- Delivery semantics: `docs/adr/0001-at-least-once-delivery.md`.
