#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$HOME/.config/oakley_2/.env}"
VENV_DIR="${VENV_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/oakley_2/.venv}"
VENV_PYTHON="$VENV_DIR/bin/python"

if [[ -f "$ENV_FILE" ]]; then
  eval "$("$VENV_PYTHON" "$ROOT_DIR/scripts/load_env.py" "$ENV_FILE")"
fi

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
RELOAD="${RELOAD:-true}"

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "Missing virtualenv at $VENV_DIR"
  echo "Create it and install dependencies before starting the server."
  exit 1
fi

if [[ "${CHATBOT_TEST_MODE:-true}" == "true" ]]; then
  echo "Starting server in test mode. Set CHATBOT_TEST_MODE=false for live OpenAI/AWS behavior."
else
  echo "Starting server in live mode."
fi

cd "$ROOT_DIR"

if [[ "$RELOAD" == "true" ]]; then
  exec "$VENV_PYTHON" -m uvicorn app:app --host "$HOST" --port "$PORT" --reload
else
  exec "$VENV_PYTHON" -m uvicorn app:app --host "$HOST" --port "$PORT"
fi
