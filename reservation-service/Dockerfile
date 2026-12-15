FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /bin/uv
WORKDIR /app
COPY reservation-service/pyproject.toml reservation-service/uv.lock reservation-service/README.md ./
COPY reservation-service/src ./src
RUN uv sync --frozen --no-dev
COPY reservation-service/openapi.yaml ./openapi.yaml
COPY contrats/evenements ./contrats/evenements
ENV PATH="/app/.venv/bin:$PATH"
CMD ["uvicorn", "reservation.main:app", "--host", "0.0.0.0", "--port", "3000"]
