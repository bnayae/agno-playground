# AgentOS app image. Built on the host, pushed to localhost:5001 (ADR 0006).
FROM ghcr.io/astral-sh/uv:0.11.14 AS uv

FROM python:3.12.12-slim-bookworm AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so code edits reuse this layer.
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12.12-slim-bookworm
# Non-root, with a writable HOME: yfinance keeps a cache there.
RUN useradd --create-home --uid 10001 app
COPY --from=build --chown=app:app /app /app
USER app
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 7777
CMD ["uvicorn", "agno_demo.main:app", "--host", "0.0.0.0", "--port", "7777"]
