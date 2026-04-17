# PROJECT_STATUS.md

## Snapshot

Date: 2026-04-17

This project is an early-stage chatbot service prototype with useful building blocks already present, but it is not yet a production-ready Red Butte Garden assistant.

The service goal is clear:

- Provide an AI chatbot that can be integrated into an external Django web application
- Answer questions about Red Butte Garden events and the Outdoor Concert Series
- Answer Garden visitor questions
- Eventually answer plant and gardening questions with high-quality, grounded responses

## Overall Assessment

Status: prototype with partial implementation

What is solid already:

- Basic API service exists
- Authentication and token generation exist
- Conversation persistence exists
- Concert cache retrieval exists
- FAQ scraping plus embeddings exists
- The repo shows a consistent intent toward Red Butte-specific answers

What is not launch-ready:

- `/chat` currently returns a static test response
- Core answer quality depends on local caches and prompt design more than a reliable content pipeline
- Gardening knowledge is not implemented as a grounded capability
- There are no tests or quality checks protecting regressions
- Cost and latency are likely higher than necessary because of multi-step model use

## Implemented Today

### API and auth

- FastAPI app with endpoints for login, registration, refresh token, API token generation, and chat
- JWT-based access and API tokens
- SQLite persistence for users, tokens, sessions, and messages

### Chatbot pipeline

- Short chat history loaded and saved via DynamoDB
- Concert-name extraction via a small OpenAI-backed agent
- Concert event lookup using fuzzy matching over a local JSON cache
- FAQ similarity lookup using OpenAI embeddings
- Final response generation with suggested prompts
- HTML formatting done via an additional LLM call

### Data ingestion

- Concert cache refresh script backed by a Power Automate endpoint
- FAQ scraping script that pulls from `https://redbuttegarden.org/concerts/concert-faq/`

### Deployment direction

- Early Zappa config suggests intended AWS Lambda deployment

## What Is In Progress Or Implied

- Positioning the bot as a Red Butte-specific concierge rather than a general chatbot
- Using cached official content to reduce hallucinations
- Supporting external application integration via API token auth

These are present in intent, but not yet tightened into a clean, production-oriented system.

## Missing Or Weak Areas

### 1. Real chat path is disabled

The most immediate blocker is that `app.py` is hardcoded to return `"Testing"` from `/chat`. This prevents meaningful product validation and makes it difficult to know what the real user experience would be.

### 2. Red Butte source-of-truth strategy is incomplete

The project already scrapes one FAQ page and stores concert event data, but it does not yet establish a comprehensive official-content pipeline for:

- General visitor information
- Hours and closures
- Admissions and membership details
- Garden classes or programs
- Plant collections and gardening content

### 3. Plant and gardening support is mostly aspirational

The repo goal includes plant and gardening help, but the current implementation is primarily concert-focused. There is no dedicated gardening corpus, retrieval pipeline, or expert-approved content source.

### 4. Cost and latency are higher than they need to be

A likely full response currently requires:

- An extraction model call
- A synthesis model call
- A formatting model call
- Embedding use for FAQ generation and retrieval

This may be acceptable in a prototype but is not ideal for a low-cost production service.

### 5. Operational setup is under-documented

The runtime assumes:

- OpenAI credentials
- AWS DynamoDB
- Power Automate concert cache refresh

These dependencies are not yet documented as a coherent setup flow.

### 6. Testing and evaluation are absent

There are effectively no automated tests or evaluation datasets for:

- Auth flows
- Chat endpoint contract
- Retrieval correctness
- Hallucination resistance
- Response latency

## Recommended Near-Term Roadmap

### Phase 1: Make the current prototype honest and testable

- Re-enable the real chatbot path behind an environment flag
- Add a local dev mode that can use canned fixtures instead of live model calls
- Document required environment variables and services
- Add minimal endpoint and retrieval tests

Target outcome:

- The service can be run, understood, and evaluated without guesswork

### Phase 2: Strengthen grounding while lowering cost

- Replace the HTML formatting model call with deterministic rendering
- Move toward one synthesis call per user message
- Normalize official Red Butte content into typed caches
- Add freshness timestamps and cache refresh commands

Target outcome:

- Better reliability, lower cost, faster responses

### Phase 3: Expand supported knowledge

- Add retrieval over broader Red Butte website content
- Decide how plant and gardening content will be sourced and approved
- Introduce topic routing so plant questions and concert questions follow different retrieval paths

Target outcome:

- Wider answer coverage without sacrificing grounding

### Phase 4: Production integration hardening

- Define the Django integration contract
- Add rate limiting, request logging, and error monitoring
- Finalize deployment target and secrets management
- Add answer quality evaluation and regression checks

Target outcome:

- A supportable production service

## Recommended Architecture Direction

The strongest current recommendation is a retrieval-first architecture with light orchestration.

Suggested direction:

1. Build official content caches from `redbuttegarden.org` and other designated Red Butte feeds.
2. Route requests by topic using deterministic logic or a very small model.
3. Retrieve the best supporting content.
4. Use a single LLM call for synthesis when needed.
5. Render structured HTML in code.

Why this is the best fit:

- Lower cost than the current multi-agent flow
- Easier to reason about and debug
- Better aligned with official-source grounding
- More maintainable for a narrow-domain assistant

## Alternative Implementations To Consider

### Keep FastAPI as a standalone chatbot service

Best when the Django application should stay decoupled.

Why it may be better:

- Clear API boundary
- Independent scaling and release cadence

Why it may be worse:

- More infra and deployment complexity

### Move logic into Django directly

Best when the same team owns the host app and wants simplicity.

Why it may be better:

- Easier deployment and auth integration
- Shared admin and data models

Why it may be worse:

- Tighter coupling between chatbot and site releases

### Keep embeddings only for selected domains

Best when semantic matching is helpful but cost-sensitive.

Why it may be better:

- Retains semantic search for harder questions
- Avoids overusing embeddings for everything

Why it may be worse:

- Requires careful evaluation to know where lexical search is enough

### Prefer keyword, fuzzy, or rule-based retrieval for high-structure facts

Good candidates:

- Concert names
- Hours
- Ticketing rules
- Membership policies

Why it may be better:

- Cheaper
- More predictable

Why it may be worse:

- Less flexible for ambiguous natural-language questions

## MCP Server Opportunities

MCP should be considered if the project evolves beyond a single narrow service and needs reusable content tools.

Promising MCP use cases:

- Official-content MCP server exposing hours, events, FAQ, closures, and admissions data
- Gardening knowledge MCP server exposing curated plant care and horticulture content
- Internal operations MCP server exposing cache freshness, scrape status, and content diff tools

Why MCP could help:

- Reusable trusted tools across assistants and applications
- Cleaner separation between content retrieval and response generation
- Better long-term support for multi-agent workflows

Why MCP may be premature today:

- The current repo still needs a simpler, reliable first version
- A direct Python retrieval layer is cheaper to implement right now

## Source-Of-Truth Policy Recommendation

The assistant should prefer official Red Butte Garden content whenever available.

Recommended rule set:

- `redbuttegarden.org` is the primary public source of truth
- Official event feeds from Red Butte systems can be co-equal if validated
- Cached data must carry freshness metadata
- If the cache is stale or incomplete, the bot should communicate uncertainty instead of guessing

This is especially important for:

- Concert dates and ticket status
- Garden hours and closures
- Membership and admissions details
- Seasonal programs and events

## Immediate Priorities

- Document and stabilize the runtime dependencies
- Re-enable the real chat flow safely
- Eliminate unnecessary model calls
- Expand official-content ingestion beyond the concert FAQ
- Decide how gardening knowledge will be grounded
- Add basic automated tests

## Success Criteria For A First Useful Release

- Django app can authenticate and call the chatbot reliably
- Assistant answers common Red Butte visitor and concert questions accurately
- Answers are grounded in official content
- Response time feels fast enough for web chat
- Per-message cost stays low enough for expected traffic
- Unsupported or uncertain questions are handled gracefully

## Current Confidence

Confidence that the repo contains a viable foundation: medium

Confidence that it is close to launch as-is: low

Confidence that a high-quality, low-cost version can be reached with incremental changes: high
