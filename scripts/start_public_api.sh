#!/bin/sh
set -eu
umask 077

ROOT="/Users/tejalkesarkar/projects/multi-agent-ai-data-analyst"
STATE_DIR="$HOME/.mosaic-analyst"
SOCKET_DIR="$STATE_DIR/run"
SOCKET="$SOCKET_DIR/api.sock"
PATH="/opt/homebrew/bin:/opt/homebrew/sbin:$ROOT/.venv/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PATH
cd "$ROOT"

mkdir -p "$SOCKET_DIR"
chmod 700 "$STATE_DIR" "$SOCKET_DIR"

if [ -e "$SOCKET" ]; then
  if [ ! -S "$SOCKET" ]; then
    echo "Unexpected non-socket file at API socket path." >&2
    exit 1
  fi
  if /usr/sbin/lsof -nU "$SOCKET" >/dev/null 2>&1; then
    echo "API socket is already in use. Refusing duplicate startup." >&2
    exit 1
  fi
  rm -f "$SOCKET"
fi

DOCKER="$(command -v docker || true)"
if [ -z "$DOCKER" ]; then
  echo "Docker CLI is unavailable." >&2
  exit 1
fi

attempt=0
while [ "$attempt" -lt 180 ]; do
  DB_HEALTH=$("$DOCKER" inspect --format "{{.State.Health.Status}}" multi_agent_analyst_postgres 2>/dev/null || true)
  OLLAMA_READY=0
  if /usr/bin/curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    OLLAMA_READY=1
  fi

  if [ "$DB_HEALTH" = "healthy" ] && [ "$OLLAMA_READY" -eq 1 ]; then
    break
  fi

  attempt=$((attempt + 1))
  sleep 5
done

if [ "$attempt" -ge 180 ]; then
  echo "Startup timed out waiting for healthy PostgreSQL and Ollama." >&2
  exit 1
fi

echo "Dependencies healthy. Starting production API on private Unix socket."
exec "$ROOT/.venv/bin/uvicorn" multi_agent_ai_data_analyst.api:app --uds "$SOCKET" --log-level info
