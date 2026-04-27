#!/usr/bin/env sh
# Entrypoint — switches runtime role based on the MODE environment variable.
# All modes use the same Docker image.
set -e

MODE="${MODE:-all}"
echo "[entrypoint] MODE=${MODE}"

# Ensure we're in /app so alembic.ini and the app/ package are on the path.
# PYTHONPATH=/app is set in the Dockerfile so `app.*` imports always resolve.
cd /app

case "$MODE" in
  web)
    exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
    ;;
  scheduler)
    exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
    ;;
  worker-rag-ingestion|worker-rag-chat|worker-notification|worker-all)
    exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
    ;;
  all|local)
    exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
    ;;
  migrate)
    echo "[entrypoint] Running: alembic upgrade head"
    exec python -m alembic upgrade head
    ;;
  *)
    echo "[entrypoint] Unknown MODE: ${MODE}" >&2
    exit 1
    ;;
esac
