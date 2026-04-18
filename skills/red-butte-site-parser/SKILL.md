---
name: red-butte-site-parser
description: Parse public pages on the redbuttegarden.org domain to answer Red Butte Garden questions with current site-grounded facts. Use when Codex needs to fetch or inspect live Red Butte Garden webpages for details that are missing, stale, or ambiguous in local caches, especially concert on-sale timing, member presale information, visitor info, hours, admission policies, FAQ answers, and event details.
---

# Red Butte Site Parser

## Overview

Use this skill when the local concert cache or FAQ cache is not enough and the answer should come from the official Red Butte Garden website. Fetch the most relevant `redbuttegarden.org` page, extract readable text plus links, and cite the page URL in the final answer.

## Workflow

1. Pick the most likely official page first instead of browsing broadly.
For concert timing, ticket sale timing, and presales, start with `https://redbuttegarden.org/concerts/` and then try the concert FAQ page if needed.

2. Run the parser script on the page you want to inspect.
Use `scripts/parse_red_butte_page.py` to fetch the page, remove boilerplate, and rank the most relevant lines for the question.

3. Look for exact wording before paraphrasing.
Prefer phrases such as `member pre-sale`, `public on sale`, `tickets go on sale`, `concerts announced`, `hours`, `admission`, or other page text that directly answers the user question.

4. Include the official page link in the response.
If the page names a date, time, or policy, mention it directly and point the user to the source page.

5. Say when the page does not clearly answer the question.
If the page is missing the requested fact, say that the official page does not clearly specify it instead of inferring from related data.

## Commands

Fetch a page and rank lines relevant to the question:

```bash
./.venv/bin/python skills/red-butte-site-parser/scripts/parse_red_butte_page.py \
  --url https://redbuttegarden.org/concerts/ \
  --query "When is the Red Butte Garden member pre-sale?"
```

Fetch a page without ranking and inspect extracted links:

```bash
./.venv/bin/python skills/red-butte-site-parser/scripts/parse_red_butte_page.py \
  --url https://redbuttegarden.org/concerts/ \
  --top 8
```

Parse a saved HTML file for offline debugging:

```bash
./.venv/bin/python skills/red-butte-site-parser/scripts/parse_red_butte_page.py \
  --html-file /tmp/sample-red-butte-page.html \
  --url https://redbuttegarden.org/concerts/ \
  --query "member pre-sale"
```

## Parsing Notes

- The script only accepts `redbuttegarden.org` URLs.
- It extracts the page title, candidate content blocks, and visible links from the main content area.
- Query ranking is keyword-based and deterministic so you can see why a line surfaced.
- If live fetching is blocked by the sandbox, rerun with escalated permissions rather than guessing.

## Answering Rules

Use the official website over local caches when they disagree.

Do not treat concert cache fields as authoritative for information the public website states more clearly.

For concert ticket timing questions, explicitly distinguish:
- member presale
- public on-sale
- sold out or not yet on sale

If the page only provides partial information, say exactly what was found and what remains unclear.

## Resource

`scripts/parse_red_butte_page.py`
Use this helper to fetch an official Red Butte page, strip boilerplate, and rank the most relevant lines and links for a query.
