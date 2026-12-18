FROM ghcr.io/astral-sh/uv:0.11.6 AS uv
FROM python:3.13-slim
COPY --from=uv /uv /usr/local/bin/
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project && useradd -m pilot && chown pilot /srv
COPY --chown=pilot . .
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER pilot
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
