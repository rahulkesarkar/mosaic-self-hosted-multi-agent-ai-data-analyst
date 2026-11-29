#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if ! command -v uv >/dev/null 2>&1; then
  echo "ERROR: uv is required but was not found on PATH." >&2
  exit 1
fi

printf '\n===== SYNCHRONIZE PROJECT ENVIRONMENT =====\n'
uv sync

printf '\n===== FORMAT DATABASE FOUNDATION PYTHON FILES =====\n'
uv run ruff format \
  src/multi_agent_ai_data_analyst/data_generation \
  scripts \
  tests

printf '\n===== LINT DATABASE FOUNDATION PYTHON FILES =====\n'
uv run ruff check \
  src/multi_agent_ai_data_analyst/data_generation \
  scripts \
  tests

printf '\n===== VERIFY FORMATTING =====\n'
uv run ruff format --check \
  src/multi_agent_ai_data_analyst/data_generation \
  scripts \
  tests

printf '\n===== RUN AUTOMATED TESTS =====\n'
uv run pytest -q

printf '\n===== GENERATE DETERMINISTIC SYNTHETIC DATA =====\n'
SEED_OUTPUT_DIR="${SEED_OUTPUT_DIR:-artifacts/seed_data}"
if [[ "$SEED_OUTPUT_DIR" != /* ]]; then
  SEED_OUTPUT_DIR="$PROJECT_ROOT/$SEED_OUTPUT_DIR"
fi
if [[ -d "$SEED_OUTPUT_DIR" ]] && [[ -n "$(find "$SEED_OUTPUT_DIR" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  echo "ERROR: $SEED_OUTPUT_DIR is not empty; refusing to overwrite generated or unrelated files." >&2
  echo "Set SEED_OUTPUT_DIR to a new path and rerun this script." >&2
  exit 1
fi

uv run python scripts/generate_synthetic_data.py \
  --seed 20261125 \
  --output-dir "$SEED_OUTPUT_DIR"

printf '\n===== DATABASE FOUNDATION PREPARATION COMPLETE =====\n'
printf 'Generated files: %s\n' "$SEED_OUTPUT_DIR"
printf 'The PostgreSQL DDL has NOT been executed. Database provisioning is a separate next step.\n'
