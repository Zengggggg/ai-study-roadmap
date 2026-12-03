# Platform package boundary

`assistant-platform` chỉ cung cấp database session, request context và RabbitMQ
transport. ORM, repository, policy và migration nghiệp vụ luôn thuộc service sở hữu.

Package này được cài từ source local và version độc lập qua `packages/platform/pyproject.toml`.
