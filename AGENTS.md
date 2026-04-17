# AGENTS.md

## Purpose

This repository is building an AI-powered chatbot service that can be embedded into an external Django web application. The intended chatbot audience is visitors to Red Butte Garden & Arboretum. The assistant should answer questions about:

- Red Butte Garden events
- The Outdoor Concert Series
- General Garden visitor information
- Plants, horticulture, and gardening topics that are relevant to Red Butte Garden users

The highest-priority product goal is a low-cost system that still feels fast, accurate, and useful. Cost control matters more than technical novelty.

## Current Reality

The codebase already contains a workable service skeleton, but it is not yet a production-ready Red Butte Garden assistant.

Today the project has:

- A FastAPI service with auth endpoints and a `/chat` endpoint
- SQLite-backed local persistence for users, tokens, and chat transcripts
- DynamoDB-backed short chat history for model context
- A local JSON cache of concert data
- A local JSON cache of concert FAQ entries with embeddings
- LLM-driven response generation using `atomic-agents` and OpenAI models

Today the project does not yet have:

- A live end-to-end chatbot response path enabled in `app.py`
- A clear Django integration contract beyond token-based API access
- A robust source-of-truth ingestion pipeline from `redbuttegarden.org`
- Plant and gardening retrieval grounded in Red Butte content
- Tests, evaluation harnesses, or monitoring for answer quality
- A clear production deployment and operations story

Important: the `/chat` endpoint is currently hardcoded into testing mode and returns a static `"Testing"` response to avoid API spend. That means the real assistant pipeline exists in code but is not what callers receive right now.

## How The Repo Is Structured

Core runtime:

- `app.py`: FastAPI entrypoint with login, register, token, and chat endpoints
- `auth.py`: JWT access token, refresh token, and API token validation
- `models.py`: SQLAlchemy models using local SQLite `test.db`
- `utils.py`: DB session helper and password hashing
- `chat_history.py`: persists conversation transcripts to SQLite

Assistant logic:

- `chatbot_agent.py`: main response generation flow
- `chatbot_schemas.py`: output schemas for structured agent responses
- `html_format_agent.py`: second LLM pass that converts answer text into HTML
- `embedding_utils.py`: OpenAI embedding calls plus cosine similarity

Data generation and retrieval:

- `generate_concert_event_cache.py`: refreshes concert cache via a Power Automate webhook
- `generate_faq_cache.py`: scrapes the Red Butte concert FAQ page and embeds entries
- `tools/get_concert_events_from_cache.py`: fuzzy search tool over concert cache
- `cache/concert_cache.json`: local concert event cache
- `cache/faq_cache_with_embeddings.json`: local FAQ cache with precomputed embeddings

Deployment:

- `zappa_settings.json`: early AWS Lambda/Zappa deployment config

## Current Architecture

The intended request flow appears to be:

1. External app calls `/chat` with API token, message, and `session_uuid`.
2. Service loads short-term chat history from DynamoDB.
3. A small LLM extracts concert names from user input.
4. The concert cache tool searches local concert JSON.
5. The service compares the prompt against precomputed FAQ embeddings.
6. A second LLM writes the final answer and suggested prompts.
7. A third LLM converts the answer to HTML.
8. Chat history is saved asynchronously to SQLite, while short-term context is stored in DynamoDB.

This architecture is functional in spirit, but currently too expensive and brittle for a production-first implementation.

## Main Gaps To Keep In Mind

- The live endpoint does not use the real assistant.
- The assistant is optimized almost entirely for concert FAQ plus concert lookup.
- Plant and gardening support is not implemented in any grounded way.
- `redbuttegarden.org` is not yet the reliable system of record for all supported answer types.
- Multiple storage systems are used at once without a clear reason: SQLite, DynamoDB, local JSON caches, and AWS deployment config.
- The HTML conversion step uses another model call, which increases cost and latency.
- There is no evaluation loop to detect hallucinations or stale answers.

## Working Principles For Future Agents

- Treat `redbuttegarden.org` as the preferred source of truth for Garden-specific facts.
- Prefer deterministic retrieval and formatting over extra LLM calls when equivalent quality is possible.
- Preserve the low-cost requirement unless a more capable option clearly improves user experience enough to justify it.
- Avoid adding more moving parts unless they reduce operational risk or materially improve answer quality.
- Do not overwrite user changes in existing files. `app.py` already has an uncommitted local modification.
- Favor simple, inspectable pipelines over agentic complexity.
- Implement new functionality with security best practices in mind by default.
- Do not introduce workflows that encourage secrets in command-line arguments, committed files, logs, or example values that look real.
- Prefer environment-based secrets loading, least-privilege credentials, explicit auth checks, and safe defaults over convenience shortcuts.

## Recommended Product Direction

The most sensible near-term architecture is:

1. Ingest and normalize Red Butte website content into structured local data.
2. Use cheap routing logic to decide whether a question is about concerts, visitor info, plants, or unsupported topics.
3. Run retrieval against the relevant structured cache.
4. Call an LLM only when synthesis is needed.
5. Format HTML directly in code or templates instead of using a second model call.

This keeps quality high while reducing cost, latency, and failure points.

## Alternative Implementations Worth Considering

### 1. Lean retrieval-first service

Best default option for cost control.

- Keep FastAPI as the chatbot microservice
- Build a normalized content store from `redbuttegarden.org`
- Use simple retrieval plus one answer-generation call
- Replace HTML LLM formatting with deterministic rendering
- Keep embeddings only where they outperform keyword or fuzzy matching

Pros:

- Lowest operational and model cost
- Easier to debug
- Faster responses

Tradeoff:

- Requires care in content extraction and chunking to stay accurate

### 2. Django-native implementation

Best if the external Django application is owned by the same team and long-term simplicity matters more than service separation.

- Move most logic into a Django app or internal library
- Keep model calls in-process
- Use Django admin or management commands for cache refreshes

Pros:

- Fewer services to operate
- Easier auth and deployment story

Tradeoff:

- Couples chatbot release cycle to the host app

### 3. Hybrid FAQ plus knowledge-base RAG

Best if scope expands beyond concerts into gardening education and seasonal content.

- Keep structured FAQ answers for common high-confidence topics
- Add a knowledge base index for horticulture and visitor content
- Use a stronger model only for harder synthesis questions

Pros:

- Better answer breadth
- Good balance of cost and quality

Tradeoff:

- More ingestion and evaluation work

## Model Strategy Guidance

Use the cheapest model that still preserves acceptable latency and answer quality for each stage.

Recommended pattern:

- Deterministic routing when possible
- Very small model or no model for intent classification
- Small or mid-tier model for final answer synthesis only
- No model for HTML formatting

Avoid spending tokens on:

- Reformatting plain text into HTML
- Repeated extraction passes that can be replaced with code
- Embedding regeneration on every request

## Source-Of-Truth Guidance

When answering Red Butte-specific questions:

- Prefer content directly scraped or synced from `redbuttegarden.org`
- Prefer structured event data sourced from official Red Butte systems
- Add timestamps or freshness metadata to cached content
- If content is stale or missing, the assistant should say so rather than confidently inventing an answer

If two data sources disagree, prefer the official Red Butte website or a clearly designated internal Red Butte feed.

## MCP Server Considerations

MCP server functionality may make sense if the project grows into multiple tools, agents, or clients that all need the same trusted content layer.

Good MCP candidates:

- A Red Butte content server exposing official hours, admissions, FAQ, events, concerts, and seasonal notices
- A horticulture knowledge server exposing curated plant and gardening content approved by the team
- An internal operations server for cache freshness, ingestion status, and content diff inspection

MCP is probably worth it if:

- Multiple applications or agents need the same trusted tools
- You want a clean separation between retrieval tools and chat orchestration
- You need reusable content access with tight permissions and auditability

MCP is probably not worth it yet if:

- Only this one service will use the data
- A simple Python module or local retrieval layer is enough
- The team needs to ship quickly with minimal infra

## Highest-Value Next Tasks

- Re-enable the real `/chat` path behind a safe configuration flag
- Remove the extra LLM HTML formatting pass
- Replace or supplement the Power Automate concert cache flow with a clearer ingestion pipeline
- Expand retrieval to cover official Garden visitor info beyond concert FAQ
- Define how plant and gardening answers will be grounded
- Add basic tests for auth, chat contract, and retrieval behavior
- Add freshness metadata and documented cache refresh procedures
- Define the API contract expected by the external Django app

## Known Risks

- Static test mode may hide runtime failures in the actual assistant pipeline
- Current architecture makes multiple model calls per answer
- Local JSON caches can go stale silently
- DynamoDB is assumed by runtime code but not documented in setup
- Zappa config suggests AWS Lambda deployment, but the rest of the repo still feels local/prototype-oriented
- Plant and gardening questions may currently produce weak or ungrounded answers

## If You Are The Next Agent

Start by verifying:

- Whether `/chat` is still in testing mode
- Whether the cached data is fresh
- Whether the product should remain a standalone FastAPI service or move closer to Django
- Which Red Butte content domains are in scope for launch

Then prioritize implementation that reduces cost while improving answer grounding.
