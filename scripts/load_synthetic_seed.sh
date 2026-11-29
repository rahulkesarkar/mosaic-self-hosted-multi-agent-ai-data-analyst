#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f .env ]]; then
  echo "ERROR: .env does not exist. Run scripts/create_local_env.py first." >&2
  exit 1
fi

if [[ ! -d artifacts/seed_data ]]; then
  echo "ERROR: artifacts/seed_data does not exist. Run scripts/generate_synthetic_data.py first." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

: "${POSTGRES_DB:?POSTGRES_DB missing from .env}"
: "${POSTGRES_USER:?POSTGRES_USER missing from .env}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD missing from .env}"

for table in categories customers marketing_campaigns products orders order_items payments return_events; do
  if [[ ! -f "artifacts/seed_data/$table.csv" ]]; then
    echo "ERROR: Missing seed CSV: artifacts/seed_data/$table.csv" >&2
    exit 1
  fi
done

if ! command -v psql >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    LIBPQ_BIN="$(brew --prefix libpq 2>/dev/null || true)"
    if [[ -n "$LIBPQ_BIN" && -x "$LIBPQ_BIN/bin/psql" ]]; then
      PATH="$LIBPQ_BIN/bin:$PATH"
      export PATH
    fi
  fi
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "ERROR: psql client not found. Install it with: brew install libpq" >&2
  exit 1
fi

export PGPASSWORD="$POSTGRES_PASSWORD"
printf '\n===== LOAD SYNTHETIC BUSINESS DATA =====\n'
psql --no-psqlrc \
  --host 127.0.0.1 \
  --port 54329 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set ON_ERROR_STOP=1 \
  --file database/seed/load_seed.psql
unset PGPASSWORD

echo "Seed loader completed. The loader does not truncate or delete existing data; duplicate keys cause the transaction to fail."
