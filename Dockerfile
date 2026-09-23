FROM ghcr.io/astral-sh/uv:0.8.22 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
RUN uv sync --frozen --no-dev --no-editable --no-cache

FROM python:3.12-slim
RUN groupadd --system --gid 10001 worker && useradd --system --uid 10001 --gid worker --home-dir /app worker
WORKDIR /app
COPY --from=build --chown=worker:worker /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER worker
ENTRYPOINT ["palgam-ai"]
CMD ["--help"]
