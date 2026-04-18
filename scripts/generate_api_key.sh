#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$HOME/.config/oakley_2/.env}"
VENV_DIR="${VENV_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/oakley_2/.venv}"
VENV_PYTHON="$VENV_DIR/bin/python"

if [[ -f "$ENV_FILE" ]]; then
  eval "$("$VENV_PYTHON" "$ROOT_DIR/scripts/load_env.py" "$ENV_FILE")"
fi

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "Missing virtualenv at $VENV_DIR"
  echo "Create it and install dependencies before generating an API key."
  exit 1
fi

SERVICE_URL="${CHATBOT_SERVICE_URL:-http://127.0.0.1:8000}"
USERNAME="${1:-${CHATBOT_ADMIN_USERNAME:-}}"
PASSWORD="${CHATBOT_ADMIN_PASSWORD:-}"
CURL_OPTS=(--silent --show-error --fail --connect-timeout 3 --max-time 15)

if [[ -z "$USERNAME" ]]; then
  echo "Usage: $0 <username>"
  echo "You can also set CHATBOT_ADMIN_USERNAME in ENV_FILE."
  exit 1
fi

if [[ -z "$PASSWORD" ]]; then
  read -r -s -p "Password for $USERNAME: " PASSWORD
  echo
fi

python_json_get() {
  local expression="$1"
  "$VENV_PYTHON" -c "import json,sys; print(json.load(sys.stdin)$expression)"
}

http_get_json() {
  local path="$1"
  SERVICE_URL="$SERVICE_URL" PATH_SUFFIX="$path" \
    "$VENV_PYTHON" - <<'PY'
import json
import os
import urllib.error
import urllib.request

url = os.environ["SERVICE_URL"].rstrip("/") + os.environ["PATH_SUFFIX"]
request = urllib.request.Request(url, method="GET")

try:
    with urllib.request.urlopen(request, timeout=15) as response:
        print(json.dumps({"status": response.status, "body": response.read().decode()}))
except urllib.error.HTTPError as exc:
    print(json.dumps({"status": exc.code, "body": exc.read().decode()}))
except Exception as exc:
    print(json.dumps({"status": 0, "body": str(exc)}))
PY
}

http_post_form_json() {
  local path="$1"
  local bearer_token="${2:-}"
  SERVICE_URL="$SERVICE_URL" PATH_SUFFIX="$path" USERNAME="$USERNAME" PASSWORD="$PASSWORD" BEARER_TOKEN="$bearer_token" \
    "$VENV_PYTHON" - <<'PY'
import json
import os
import urllib.error
import urllib.parse
import urllib.request

url = os.environ["SERVICE_URL"].rstrip("/") + os.environ["PATH_SUFFIX"]
headers = {}
bearer_token = os.environ.get("BEARER_TOKEN", "")
if bearer_token:
    headers["Authorization"] = f"Bearer {bearer_token}"

data = None
if os.environ["PATH_SUFFIX"] in {"/register", "/login"}:
    data = urllib.parse.urlencode(
        {
            "username": os.environ["USERNAME"],
            "password": os.environ["PASSWORD"],
        }
    ).encode()

request = urllib.request.Request(url, data=data, headers=headers, method="POST")

try:
    with urllib.request.urlopen(request, timeout=15) as response:
        print(json.dumps({"status": response.status, "body": response.read().decode()}))
except urllib.error.HTTPError as exc:
    print(json.dumps({"status": exc.code, "body": exc.read().decode()}))
except Exception as exc:
    print(json.dumps({"status": 0, "body": str(exc)}))
PY
}

healthcheck_response="$(http_get_json "/openapi.json")"
healthcheck_status="$(printf '%s' "$healthcheck_response" | python_json_get "['status']")"

if [[ "$healthcheck_status" != "200" ]]; then
  echo "Chatbot service is not reachable at $SERVICE_URL"
  echo "Start it first with: ./scripts/run_server.sh"
  exit 1
fi

echo "Ensuring user exists at $SERVICE_URL ..."
register_response="$(http_post_form_json "/register")"
register_status="$(printf '%s' "$register_response" | python_json_get "['status']")"
register_body="$(printf '%s' "$register_response" | python_json_get "['body']")"

if [[ "$register_status" == "400" && "$register_body" == *"Username already exists"* ]]; then
  echo "User already exists, continuing to login."
elif [[ "$register_status" == "200" ]]; then
  echo "Registration response: $register_body"
else
  echo "Registration failed: $register_body"
  exit 1
fi

echo "Logging in..."
login_response="$(http_post_form_json "/login")"
login_status="$(printf '%s' "$login_response" | python_json_get "['status']")"
login_body="$(printf '%s' "$login_response" | python_json_get "['body']")"

if [[ "$login_status" != "200" ]]; then
  echo "Login failed: $login_body"
  exit 1
fi

access_token="$(printf '%s' "$login_body" | python_json_get "['access_token']")"

echo "Generating API token..."
api_response="$(http_post_form_json "/generate-api-token" "$access_token")"
api_status="$(printf '%s' "$api_response" | python_json_get "['status']")"
api_body="$(printf '%s' "$api_response" | python_json_get "['body']")"

if [[ "$api_status" != "200" ]]; then
  echo "API token generation failed: $api_body"
  exit 1
fi

api_token="$(printf '%s' "$api_body" | python_json_get "['api_token']")"

echo
echo "CHATBOT_API_KEY=$api_token"
echo
echo "Add that value to: $ENV_FILE"
