# ── Stage 1: Build React frontend ──────────────────────────────────────────
FROM node:20-alpine AS frontend-build

WORKDIR /frontend

# Install deps first (layer-cached until package.json changes)
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install

# Copy source and build
# Vite outDir is set to "../backend/static" in vite.config.ts, so the built
# artefacts end up at /backend/static inside this stage.
COPY frontend/ .
RUN npm run build


# ── Stage 2: Python backend + built frontend ────────────────────────────────
FROM python:3.12-slim AS runtime

# Runtime system deps: asyncpg needs gcc+libpq, pypdf needs nothing extra
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

# uv — fast Python package installer
RUN pip install --no-cache-dir uv

WORKDIR /app

# Copy project manifest and source
COPY backend/pyproject.toml backend/alembic.ini ./
COPY backend/alembic/ ./alembic/
COPY backend/app/  ./app/
COPY scripts/entrypoint.sh /entrypoint.sh
# Strip Windows CR characters (\r) so the shebang works on Linux
RUN sed -i 's/\r//' /entrypoint.sh && chmod +x /entrypoint.sh

# Install all Python runtime dependencies.
# uv resolves from pyproject.toml; PYTHONPATH=/app lets Python find the
# local `app/` package at runtime without an editable install.
RUN uv pip install --system --no-cache \
        "fastapi[standard]>=0.115" \
        "uvicorn[standard]>=0.30" \
        "sqlalchemy[asyncio]>=2.0" \
        "asyncpg>=0.29" \
        "alembic>=1.13" \
        "pydantic-settings>=2.3" \
        "openai>=1.35" \
        "tiktoken>=0.7" \
        "pypdf>=4.2" \
        "pgvector>=0.3" \
        "nats-py>=2.7" \
        "apscheduler>=3.10" \
        "python-multipart>=0.0.9" \
        "aiofiles>=24.1" \
        "structlog>=24.1"

# Copy built React app — served by FastAPI StaticFiles at runtime
COPY --from=frontend-build /backend/static ./static/

# Writable upload directory (override with a volume/PVC mount in prod)
RUN mkdir -p uploads

# Make app importable without an editable install
ENV PYTHONPATH=/app

# Non-root user
RUN addgroup --gid 1001 appgroup \
 && adduser  --uid 1001 --gid 1001 --disabled-password --gecos "" appuser \
 && chown -R appuser:appgroup /app /entrypoint.sh
USER appuser

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
