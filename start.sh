#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -f "static/dist/index.html" ] && [ -d "frontend" ]; then
  (cd frontend && npm run build)
fi
PYTHON_BIN=""
for candidate in \
  "$PWD/.venv/bin/python" \
  "$PWD/../AI-Content-Studio/.venv/bin/python" \
  "$PWD/../../AI-Content-Studio/.venv/bin/python" \
  "$(command -v python3 2>/dev/null || true)"; do
  if [ -n "$candidate" ] && [ -x "$candidate" ] && "$candidate" -c "import uvicorn" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done
if [ -z "$PYTHON_BIN" ]; then
  echo "ERROR: Could not find Python with uvicorn in .venv, ../AI-Content-Studio/.venv, ../../AI-Content-Studio/.venv, or PATH." >&2
  exit 1
fi
exec "$PYTHON_BIN" -m uvicorn app:app --host 127.0.0.1 --port 8090
