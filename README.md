# Oakley 2

FastAPI chatbot service prototype for Red Butte Garden & Arboretum.

This repository is an in-progress service for answering Red Butte Garden questions about events, concerts, visitor information, and eventually plants and gardening topics. It currently includes:

- a FastAPI API with auth and `/chat` endpoints
- SQLite-backed local auth and transcript storage
- DynamoDB-backed short-term chat history for model context
- local caches for concert events and FAQ embeddings
- a sample Django consumer app in `consumer_django/`

## Current status

The project is not production-ready yet.

- `/chat` is currently in testing mode by default and returns a static `"Testing"` response to avoid API spend
- the real assistant pipeline exists in code but is not the default live response path
- some retrieval and data-refresh paths still depend on local caches and external configuration

## Quick start

1. Create a virtual environment and install dependencies:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

2. If you want to run the sample Django consumer too, install its extra requirements:

```bash
pip install -r consumer_django/requirements.txt
```

3. Copy the example environment and fill in the values you actually need:

```bash
cp .env.example .env
```

4. Start the FastAPI service:

```bash
./scripts/run_server.sh
```

## Tests

Run the local test suites with:

```bash
./scripts/run_tests.sh core
./scripts/run_tests.sh django
```

Some tests are intentionally opt-in because they require live credentials or external services. See [TESTING.md](./TESTING.md) for details.

## Environment

The repo uses environment variables for secrets and service configuration. Do not commit populated `.env` files, editor launch configs with credentials, database files, or logs.

Common variables are documented in `.env.example`, including:

- `SECRET_KEY`
- `OPENAI_API_KEY`
- `CHATBOT_TEST_MODE`
- `RED_BUTTE_DATA_API_BASE_URL`
- `RED_BUTTE_DATA_API_KEY`
- `CHATBOT_SERVICE_URL`
- `CHATBOT_API_KEY`

## Repository notes

- Root-level development workflow and testing notes live in [TESTING.md](./TESTING.md).
- The sample Django integration lives in [consumer_django/README.md](./consumer_django/README.md).
- Product and architecture context lives in [PROJECT_STATUS.md](./PROJECT_STATUS.md) and [AGENTS.md](./AGENTS.md).

## Public sharing checklist

Before pushing publicly:

- confirm no real secrets are present in tracked files
- keep `.env`, editor-specific launch configs, logs, caches, and databases untracked
- review the current `/chat` testing-mode behavior so repository consumers are not surprised
- choose and add a license explicitly if you want others to reuse the code
