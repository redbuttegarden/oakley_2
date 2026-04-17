#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env}"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
RELOAD="${RELOAD:-true}"

if [[ ! -x "$ROOT_DIR/.venv/bin/python" ]]; then
  echo "Missing virtualenv at $ROOT_DIR/.venv"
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
  exec ./.venv/bin/python -m uvicorn app:app --host "$HOST" --port "$PORT" --reload
else
  exec ./.venv/bin/python -m uvicorn app:app --host "$HOST" --port "$PORT"
fi
