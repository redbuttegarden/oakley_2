# TESTING.md

## Overview

This repository now includes a local test harness that covers the current service without requiring live OpenAI, AWS, or Power Automate access.

The default suite uses Python's built-in `unittest` so it can run in minimal environments.
Live endpoint checks can be run separately when the required live credentials and URLs are configured.

## What Is Covered

- Password hashing and verification
- Token creation and auth helpers
- Concert cache search behavior
- Chat history persistence
- FAQ and concert cache generation scripts
- FAQ similarity matching in the chatbot agent
- FastAPI endpoint flows for registration, login, refresh, API token generation, and `/chat`

## How The Tests Stay Local

The suite patches runtime dependencies during import so that:

- `SECRET_KEY`, `OPENAI_API_KEY`, and `DATABASE_URL` are set automatically
- DynamoDB is replaced with an in-memory fake table
- OpenAI and Instructor client constructors are mocked
- The database uses `tests/.test_suite.sqlite3`

## Run The Core Test Suite

```bash
~/.local/share/oakley_2/.venv/bin/python -m unittest discover -s tests -v
```

Helper script:

```bash
./scripts/run_tests.sh core
```

## Run The Live Concert Refresh Test

This test calls the real `POWER_AUTOMATE_CONCERT_DATA_FLOW_URL` and will fail if the live endpoint returns an error such as `401 Unauthorized`.

Required env vars:

- `POWER_AUTOMATE_CONCERT_DATA_FLOW_URL`

Run it with:

```bash
./scripts/run_tests.sh live
```

Equivalent direct command:

```bash
~/.local/share/oakley_2/.venv/bin/python -m unittest tests.test_live_concert_refresh -v
```

To temporarily skip it even when the endpoint URL is configured:

```bash
SKIP_LIVE_CONCERT_REFRESH_TEST=1 ./scripts/run_tests.sh core
```

## Run The Live Chatbot Smoke Tests

These tests are opt-in and are meant to exercise the real OpenAI-backed agent plus the live Red Butte website and Django-backed data API.

They cover prompts such as:

- `What non-concert events are coming up at Red Butte Garden?`
- `Tell me about Rosa woodsii.`
- `What plants are blooming right now?`
- a live official website lookup for concert presale timing

Required env vars:

- `RUN_LIVE_CHATBOT_SMOKE_TESTS=1`
- `OPENAI_API_KEY`
- `RED_BUTTE_DATA_API_BASE_URL`
- `RED_BUTTE_DATA_API_KEY`

Recommended runtime setting:

- `CHATBOT_TEST_MODE=false`

Run them with:

```bash
./scripts/run_tests.sh live
```

Equivalent direct command:

```bash
~/.local/share/oakley_2/.venv/bin/python -m unittest tests.test_live_chatbot_smoke -v
```

If `RUN_LIVE_CHATBOT_SMOKE_TESTS` is not set, the live chatbot smoke suite will be skipped.

### Running Live Tests From The Running Docker Compose Stack

If Red Butte Django is running in Docker Compose and `RED_BUTTE_DATA_API_BASE_URL` is set to the internal Compose URL:

```bash
RED_BUTTE_DATA_API_BASE_URL=http://web:8000/oakley-chat/data
```

then the simplest way to run the live suite is from inside the running `oakley-chat` container:

```bash
cd /home/dev/redbuttegarden.org
env HOME=/home/dev docker compose exec -T oakley-chat ./scripts/run_tests.sh live
```

That lets the live Oakley tests resolve the Django `web` service over the Compose network instead of trying to reach it from the host.
The `oakley-chat` container is expected to be built with all Python requirements already installed, and `run_tests.sh` will use the container's system Python directly.

## Django Consumer Boilerplate

An optional Django consumer project lives in `consumer_django/`.

It is intended to:

- Demonstrate how an external Django application can call this chatbot service
- Provide a starting point for full integration or end-to-end testing
- Make the expected API contract concrete

Its own dependency file is `consumer_django/requirements.txt`.

Typical usage after installing those dependencies:

```bash
cd consumer_django
python manage.py test
python manage.py runserver
```

Helper script:

```bash
./scripts/run_tests.sh django
```

Environment variables used by the Django boilerplate:

- `CHATBOT_SERVICE_URL`
- `CHATBOT_API_KEY`
- `DJANGO_SECRET_KEY`

## Run The Server

Default local start:

```bash
./scripts/run_server.sh
```

Live mode:

```bash
CHATBOT_TEST_MODE=false ./scripts/run_server.sh
```

Generate an API key for the Django consumer or any external caller:

```bash
./scripts/generate_api_key.sh <username>
```

Start the Django consumer with the external env file loaded:

```bash
./scripts/run_django_consumer.sh
```

By default it:

- loads `~/.config/oakley_2/.env`
- applies migrations
- starts Django on `127.0.0.1:8002`

## Default Local Paths

Host-side Oakley scripts use these defaults:

```bash
ENV_FILE=~/.config/oakley_2/.env
VENV_DIR=~/.local/share/oakley_2/.venv
```

The virtualenv default is intentionally outside the repo so the project directory can be bind-mounted into Docker without dragging a host `.venv` along with it.

## Default Env File Location

The helper scripts now look for the env file here by default:

```bash
~/.config/oakley_2/.env
```

They parse it as a dotenv file rather than sourcing it as shell, so values like `SECRET_KEY` can safely contain characters such as `$`.
The main Python entrypoints also load that same file automatically, so commands like `python manage.py runserver` and direct cache rebuild scripts can use the external env file without a separate `eval` step.

Example setup:

```bash
mkdir -p ~/.config/oakley_2
mkdir -p ~/.local/share/oakley_2
cp .env.example ~/.config/oakley_2/.env
python3 -m venv ~/.local/share/oakley_2/.venv
~/.local/share/oakley_2/.venv/bin/pip install -r requirements.txt
chmod 600 ~/.config/oakley_2/.env
```

If you already have an old in-repo virtualenv at `/home/dev/PycharmProjects/oakley_2/.venv`, you can recreate or move it to `~/.local/share/oakley_2/.venv` and then delete the repo-local copy.

You can still override the location per command:

```bash
ENV_FILE=/some/other/path/.env ./scripts/run_server.sh
ENV_FILE=/some/other/path/.env ./scripts/run_tests.sh
ENV_FILE=/some/other/path/.env ./scripts/generate_api_key.sh <username>
ENV_FILE=/some/other/path/.env ./scripts/run_django_consumer.sh
VENV_DIR=/some/other/path/.venv ./scripts/run_server.sh
VENV_DIR=/some/other/path/.venv ./scripts/run_tests.sh
VENV_DIR=/some/other/path/.venv ./scripts/generate_api_key.sh <username>
VENV_DIR=/some/other/path/.venv ./scripts/run_django_consumer.sh
```

## Notes

- The current `/chat` endpoint is still in static testing mode inside `app.py`, so the API tests assert the current `"Testing"` response.
- The Django project is intentionally optional and separate so the core service test suite does not require Django to be installed.
