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
    LIBPQ_BIN="$(brew --prefix libpq 2>/dev/null || true)"
    if [[ -n "$LIBPQ_BIN" && -x "$LIBPQ_BIN/bin/psql" ]]; then
      PATH="$LIBPQ_BIN/bin:$PATH"
      export PATH
    fi
  fi
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "ERROR: psql client not found. Install it with: brew install libpq" >&2
  echo 'Then rerun this script; it detects Homebrew libpq automatically.' >&2
  exit 1
fi

export PGPASSWORD="$POSTGRES_PASSWORD"
PSQL=(psql --no-psqlrc --host 127.0.0.1 --port 54329 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB")

printf '\n===== CHECK FOR EXISTING BUSINESS TABLES =====\n'
EXISTING_TABLE_COUNT="$("${PSQL[@]}" --tuples-only --no-align --quiet --command \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'business';")"
if [[ "$EXISTING_TABLE_COUNT" != "0" ]]; then
  unset PGPASSWORD
  echo "ERROR: business schema already contains $EXISTING_TABLE_COUNT table(s)." >&2
  echo "Refusing to reapply initial schema DDL. No existing tables were changed." >&2
  exit 1
fi

printf '\n===== APPLY INITIAL BUSINESS SCHEMA =====\n'
"${PSQL[@]}" --set ON_ERROR_STOP=1 --file database/sql/001_create_business_schema.sql
unset PGPASSWORD

echo "Initial schema DDL applied. Verify PostgreSQL catalogs and pgvector before loading data."
