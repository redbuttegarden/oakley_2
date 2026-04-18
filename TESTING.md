# TESTING.md

## Overview

This repository now includes a local test harness that covers the current service without requiring live OpenAI, AWS, or Power Automate access.

The default suite uses Python's built-in `unittest` so it can run in minimal environments.
Live endpoint checks are included automatically in the regular test run when the required live endpoint URL is configured.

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
./.venv/bin/python -m unittest discover -s tests -v
```

Helper script:

```bash
./scripts/run_tests.sh core
```

If `POWER_AUTOMATE_CONCERT_DATA_FLOW_URL` is set in your env file, the discovered test suite will also run the live concert refresh test as part of this regular run. If that endpoint starts returning `401 Unauthorized`, the core suite will fail.

## Run The Live Concert Refresh Test

This test calls the real `POWER_AUTOMATE_CONCERT_DATA_FLOW_URL` and will fail if the live endpoint returns an error such as `401 Unauthorized`.

If that env var is configured, it is also part of the regular discovered core suite.

Required env vars:

- `POWER_AUTOMATE_CONCERT_DATA_FLOW_URL`

Run it with:

```bash
./scripts/run_tests.sh live
```

Equivalent direct command:

```bash
./.venv/bin/python -m unittest tests.test_live_concert_refresh -v
```

To temporarily skip it even when the endpoint URL is configured:

```bash
SKIP_LIVE_CONCERT_REFRESH_TEST=1 ./scripts/run_tests.sh core
```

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
cp .env.example ~/.config/oakley_2/.env
chmod 600 ~/.config/oakley_2/.env
```

You can still override the location per command:

```bash
ENV_FILE=/some/other/path/.env ./scripts/run_server.sh
ENV_FILE=/some/other/path/.env ./scripts/run_tests.sh
ENV_FILE=/some/other/path/.env ./scripts/generate_api_key.sh <username>
ENV_FILE=/some/other/path/.env ./scripts/run_django_consumer.sh
```

## Notes

- The current `/chat` endpoint is still in static testing mode inside `app.py`, so the API tests assert the current `"Testing"` response.
- The Django project is intentionally optional and separate so the core service test suite does not require Django to be installed.
