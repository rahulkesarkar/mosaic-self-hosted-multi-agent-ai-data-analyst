#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f .env ]]; then
  echo "ERROR: .env does not exist. Run scripts/create_local_env.py first." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

: "${POSTGRES_DB:?POSTGRES_DB missing from .env}"
: "${POSTGRES_USER:?POSTGRES_USER missing from .env}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD missing from .env}"

if ! command -v psql >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    LIBPQ_PREFIX="$(brew --prefix libpq 2>/dev/null || true)"
    if [[ -n "$LIBPQ_PREFIX" && -x "$LIBPQ_PREFIX/bin/psql" ]]; then
      PATH="$LIBPQ_PREFIX/bin:$PATH"
      export PATH
    fi
  fi
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "ERROR: psql client not found. Install it with: brew install libpq" >&2
  exit 1
fi

export PGPASSWORD="$POSTGRES_PASSWORD"
printf '\n===== READ-ONLY POST-LOAD INTEGRITY VALIDATION =====\n'
psql --no-psqlrc \
  --host 127.0.0.1 \
  --port 54329 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set ON_ERROR_STOP=1 \
  --file database/sql/003_verify_seed_integrity.sql
unset PGPASSWORD

echo "Post-load integrity validation completed. The SQL ran in a read-only transaction."
