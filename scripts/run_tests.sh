#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$HOME/.config/oakley_2/.env}"

if [[ -f "$ENV_FILE" ]]; then
  eval "$("$ROOT_DIR/.venv/bin/python" "$ROOT_DIR/scripts/load_env.py" "$ENV_FILE")"
fi

if [[ ! -x "$ROOT_DIR/.venv/bin/python" ]]; then
  echo "Missing virtualenv at $ROOT_DIR/.venv"
  echo "Create it and install dependencies before running tests."
  exit 1
fi

MODE="${1:-all}"

run_core_tests() {
  echo "Running core unittest suite..."
  (cd "$ROOT_DIR" && ./.venv/bin/python -m unittest discover -s tests -v)
}

run_django_tests() {
  echo "Running Django consumer tests..."
  (
    cd "$ROOT_DIR/consumer_django" &&
      ../.venv/bin/python manage.py test
  )
}

run_live_concert_refresh_test() {
  echo "Running live concert refresh integration test..."
  (
    cd "$ROOT_DIR" &&
      ./.venv/bin/python -m unittest tests.test_live_concert_refresh -v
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
