#!/usr/bin/env bash
set -euo pipefail

if ! command -v brew >/dev/null 2>&1; then
  echo "ERROR: Homebrew is required to install the local container tools." >&2
  exit 1
fi

for formula in colima docker docker-compose libpq; do
  if brew list --formula --versions "$formula" >/dev/null 2>&1; then
    printf 'Already installed: %s\n' "$formula"
  else
    printf '\n===== INSTALL %s =====\n' "$formula"
    brew install "$formula"
  fi
done

COMPOSE_BIN="$(brew --prefix docker-compose)/bin/docker-compose"
if [[ ! -x "$COMPOSE_BIN" ]]; then
  echo "ERROR: Homebrew docker-compose executable not found at $COMPOSE_BIN" >&2
  exit 1
fi

PLUGIN_DIR="$HOME/.docker/cli-plugins"
mkdir -p "$PLUGIN_DIR"
PLUGIN_PATH="$PLUGIN_DIR/docker-compose"
if [[ -e "$PLUGIN_PATH" || -L "$PLUGIN_PATH" ]]; then
  if [[ "$PLUGIN_PATH" -ef "$COMPOSE_BIN" ]]; then
    echo "Docker Compose CLI plugin already points to the Homebrew executable."
  else
    echo "An existing Docker Compose plugin was found at $PLUGIN_PATH."
    echo "Leaving it unchanged to avoid overwriting user configuration."
  fi
else
  ln -s "$COMPOSE_BIN" "$PLUGIN_PATH"
fi

LIBPQ_BIN="$(brew --prefix libpq)/bin"
if [[ ! -x "$LIBPQ_BIN/psql" ]]; then
  echo "ERROR: Homebrew libpq psql executable was not found." >&2
  exit 1
fi

printf '\n===== VERIFY INSTALLED TOOLS =====\n'
docker --version
docker compose version
colima version
"$LIBPQ_BIN/psql" --version
printf '\nDocker Compose plugin installed at: %s/docker-compose\n' "$PLUGIN_DIR"
printf 'The Homebrew libpq client is available at: %s/psql\n' "$LIBPQ_BIN"
printf 'No Docker VM or database container has been started by this script.\n'
