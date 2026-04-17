#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$HOME/.config/oakley_2/.env}"
DJANGO_DIR="$ROOT_DIR/consumer_django"
PORT="${PORT:-8002}"
HOST="${HOST:-127.0.0.1}"
MIGRATE="${MIGRATE:-true}"

if [[ ! -x "$ROOT_DIR/.venv/bin/python" ]]; then
  echo "Missing virtualenv at $ROOT_DIR/.venv"
  echo "Create it and install dependencies before starting the Django consumer."
  exit 1
fi

if [[ -f "$ENV_FILE" ]]; then
  eval "$("$ROOT_DIR/.venv/bin/python" "$ROOT_DIR/scripts/load_env.py" "$ENV_FILE")"
fi

cd "$DJANGO_DIR"

if [[ "$MIGRATE" == "true" ]]; then
  echo "Applying Django migrations..."
  ../.venv/bin/python manage.py migrate
fi

echo "Starting Django consumer on http://$HOST:$PORT"
exec ../.venv/bin/python manage.py runserver "$HOST:$PORT"
