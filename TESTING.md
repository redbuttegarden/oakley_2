# TESTING.md

## Overview

This repository now includes a local test harness that covers the current service without requiring live OpenAI, AWS, or Power Automate access.

The default suite uses Python's built-in `unittest` so it can run in minimal environments.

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

## Django Consumer Boilerplate

An optional Django consumer project lives in [consumer_django](/Users/u6000791/PycharmProjects/oakley_2/consumer_django:1).

It is intended to:

- Demonstrate how an external Django application can call this chatbot service
- Provide a starting point for full integration or end-to-end testing
- Make the expected API contract concrete

Its own dependency file is:

- [consumer_django/requirements.txt](/Users/u6000791/PycharmProjects/oakley_2/consumer_django/requirements.txt:1)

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

## Notes

- The current `/chat` endpoint is still in static testing mode inside `app.py`, so the API tests assert the current `"Testing"` response.
- The Django project is intentionally optional and separate so the core service test suite does not require Django to be installed.
