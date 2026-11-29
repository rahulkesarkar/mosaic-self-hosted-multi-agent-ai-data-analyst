#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f .env ]]; then
  echo "ERROR: .env does not exist." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

: "${POSTGRES_DB:?POSTGRES_DB missing from .env}"
: "${ANALYTICS_READER_PASSWORD:?ANALYTICS_READER_PASSWORD missing from .env}"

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

export PGPASSWORD="$ANALYTICS_READER_PASSWORD"
PSQL=(psql --no-psqlrc --host 127.0.0.1 --port 54329 --username analytics_reader --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1)

printf '\n===== VERIFY APPROVED READ ACCESS =====\n'
"${PSQL[@]}" --command "SELECT COUNT(*) FROM business.customers;" >/dev/null
echo "PASS: analytics_reader can SELECT from business.customers."

expect_permission_denied() {
  local label="$1"
  local statement="$2"
  local output
  local status=0

  if output="$("${PSQL[@]}" \
    --command "SET default_transaction_read_only = off" \
    --command "BEGIN; $statement; ROLLBACK;" 2>&1)"; then
    echo "FAIL: $label unexpectedly succeeded." >&2
    exit 1
  else
    status=$?
  fi

  if [[ "$status" -eq 0 ]]; then
    echo "FAIL: $label unexpectedly succeeded." >&2
    exit 1
  fi

  if grep -Eiq 'permission denied|must be owner|permission denied to set role' <<< "$output"; then
    printf 'PASS: %s was rejected by PostgreSQL privileges.\n' "$label"
  else
    printf 'FAIL: %s failed for an unexpected reason:\n%s\n' "$label" "$output" >&2
    exit 1
  fi
}

# Each attempt is wrapped in a transaction and rolled back if it unexpectedly
# succeeds. The session setting is changed before BEGIN so the negative tests
# verify ACLs/ownership, not merely the default read-only transaction setting.
expect_permission_denied "INSERT" "INSERT INTO business.customers (customer_name, country_code, customer_segment, created_at) VALUES ('security-probe', 'US', 'consumer', CURRENT_TIMESTAMP)"
expect_permission_denied "UPDATE" "UPDATE business.customers SET customer_name = customer_name WHERE false"
expect_permission_denied "DELETE" "DELETE FROM business.customers WHERE false"
expect_permission_denied "TRUNCATE" "TRUNCATE TABLE business.customers"
expect_permission_denied "CREATE TABLE" "CREATE TABLE business.security_probe (id INTEGER)"
expect_permission_denied "ALTER TABLE" "ALTER TABLE business.customers ADD COLUMN security_probe INTEGER"
expect_permission_denied "DROP TABLE" "DROP TABLE business.customers"
expect_permission_denied "CREATE SCHEMA" "CREATE SCHEMA security_probe"
expect_permission_denied "CREATE TEMP TABLE" "CREATE TEMP TABLE security_probe (id INTEGER)"
expect_permission_denied "SET ROLE analyst_admin" "SET ROLE analyst_admin"

unset PGPASSWORD
printf '\nAll analytics_reader permission checks passed.\n'
