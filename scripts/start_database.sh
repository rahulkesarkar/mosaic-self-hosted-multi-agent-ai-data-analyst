#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f .env ]]; then
  echo "ERROR: .env does not exist. Run: uv run python scripts/create_local_env.py" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: Docker CLI is not installed or not on PATH." >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "ERROR: Docker Compose plugin is unavailable. Install/configure docker-compose." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  if ! command -v colima >/dev/null 2>&1; then
    echo "ERROR: Docker daemon is not reachable and Colima is unavailable." >&2
    echo "Run: bash scripts/install_local_container_tools.sh" >&2
    exit 1
  fi
  printf '\n===== START COLIMA WITH CONSERVATIVE LOCAL RESOURCES =====\n'
  colima start --cpus 2 --memory 2 --disk 30
fi

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker daemon is still not reachable after the Colima start attempt." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

: "${POSTGRES_DB:?POSTGRES_DB missing from .env}"
: "${POSTGRES_USER:?POSTGRES_USER missing from .env}"

printf '\n===== VALIDATE COMPOSE CONFIGURATION =====\n'
docker compose config --quiet

printf '\n===== PULL SELECTED POSTGRESQL/PGVECTOR IMAGE =====\n'
docker compose pull db
IMAGE_REF="$(docker compose config --images | head -n 1)"
docker image inspect "$IMAGE_REF" --format 'Image ID: {{.Id}} | Repo digest: {{index .RepoDigests 0}} | Platform: {{.Os}}/{{.Architecture}}'

printf '\n===== START LOCAL POSTGRESQL/PGVECTOR =====\n'
docker compose up -d db

printf '\n===== WAIT FOR DATABASE HEALTH =====\n'
for ((attempt = 1; attempt <= 30; attempt++)); do
  if docker compose exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
    docker compose ps
    echo "PostgreSQL is accepting connections. No database schema has been applied yet."
    exit 0
  fi
  sleep 2
done

echo "ERROR: PostgreSQL did not become ready within 60 seconds." >&2
docker compose logs --tail=100 db >&2
exit 1
