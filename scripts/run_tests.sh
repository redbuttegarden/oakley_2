#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_HOME="${HOME:-$ROOT_DIR}"
DEFAULT_XDG_DATA_HOME="${XDG_DATA_HOME:-$DEFAULT_HOME/.local/share}"
ENV_FILE="${ENV_FILE:-$DEFAULT_HOME/.config/oakley_2/.env}"
VENV_DIR="${VENV_DIR:-$DEFAULT_XDG_DATA_HOME/oakley_2/.venv}"
VENV_PYTHON="$VENV_DIR/bin/python"
SYSTEM_PYTHON="$(command -v python3 || command -v python || true)"
RUNNING_IN_CONTAINER=0

if [[ -f "/.dockerenv" ]]; then
  RUNNING_IN_CONTAINER=1
fi

python_has_dotenv() {
  local python_bin="$1"
  "$python_bin" -c "import dotenv" >/dev/null 2>&1
}

if [[ "$RUNNING_IN_CONTAINER" -eq 1 && -n "$SYSTEM_PYTHON" ]]; then
  PYTHON_BIN="$SYSTEM_PYTHON"
elif [[ -x "$VENV_PYTHON" ]] && python_has_dotenv "$VENV_PYTHON"; then
  PYTHON_BIN="$VENV_PYTHON"
elif [[ -n "$SYSTEM_PYTHON" ]]; then
  PYTHON_BIN="$SYSTEM_PYTHON"
else
  echo "No usable Python interpreter found."
  exit 1
fi

if [[ -f "$ENV_FILE" ]]; then
  eval "$("$PYTHON_BIN" "$ROOT_DIR/scripts/load_env.py" "$ENV_FILE")"
fi

MODE="${1:-all}"

run_core_tests() {
  echo "Running core unittest suite..."
  (cd "$ROOT_DIR" && "$PYTHON_BIN" -m unittest discover -s tests -v)
}

run_django_tests() {
  echo "Running Django consumer tests..."
  if ! "$PYTHON_BIN" -c "import django" >/dev/null 2>&1; then
    echo "Django is not installed for $PYTHON_BIN."
    echo "Install consumer_django/requirements.txt to run the Django consumer tests."
    exit 1
  fi
  (
    cd "$ROOT_DIR/consumer_django" &&
      "$PYTHON_BIN" manage.py test
  )
}

run_live_concert_refresh_test() {
  echo "Running live concert refresh integration test..."
  (
    cd "$ROOT_DIR" &&
      "$PYTHON_BIN" -m unittest tests.test_live_concert_refresh -v
  )
}

run_live_chatbot_smoke_tests() {
  echo "Running live chatbot smoke tests..."
  (
    cd "$ROOT_DIR" &&
      "$PYTHON_BIN" -m unittest tests.test_live_chatbot_smoke -v
  )
}

case "$MODE" in
  core)
    run_core_tests
    ;;
  django)
    run_django_tests
    ;;
  live)
    run_live_concert_refresh_test
    run_live_chatbot_smoke_tests
    ;;
  all)
    run_core_tests
    run_django_tests
    ;;
  *)
    echo "Usage: $0 [core|django|live|all]"
    exit 1
    ;;
esac
