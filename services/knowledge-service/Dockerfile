# syntax=docker/dockerfile:1.7
FROM python:3.12.7-slim AS builder
ENV VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv "$VIRTUAL_ENV"
WORKDIR /workspace
COPY packages/contracts ./packages/contracts
COPY packages/platform ./packages/platform
COPY services/knowledge-service ./services/knowledge-service
RUN --mount=type=cache,target=/root/.cache/pip pip install --no-compile ./packages/contracts ./packages/platform ./services/knowledge-service
FROM python:3.12.7-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libxcb1
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder --chown=app:app /workspace/services/knowledge-service /app
WORKDIR /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
