#!/usr/bin/env python3
import argparse
import json
import re
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag


ALLOWED_DOMAIN = "redbuttegarden.org"
MAIN_CONTENT_SELECTORS = (
    "main",
    "article",
    ".site-content",
    ".content-area",
    ".entry-content",
    ".page-content",
    "#content",
)
NOISE_SELECTORS = (
    "script",
    "style",
    "noscript",
    "svg",
    "form",
    "nav",
    "header",
    "footer",
)
TEXT_TAGS = ("p", "li", "h1", "h2", "h3", "h4", "td", "th")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "at",
    "but",
    "by",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "with",
}


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def validate_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host.endswith(ALLOWED_DOMAIN):
        raise ValueError(
            f"Only URLs on the {ALLOWED_DOMAIN} domain are allowed: {url}"
        )


def fetch_html(url: str, timeout: float = 20.0) -> str:
    validate_url(url)
    response = requests.get(
        url,
        timeout=timeout,
        headers={"User-Agent": "oakley-red-butte-parser/1.0"},
    )
    response.raise_for_status()
    return response.text


def get_main_content(soup: BeautifulSoup) -> Tag:
    for selector in MAIN_CONTENT_SELECTORS:
        match = soup.select_one(selector)
        if isinstance(match, Tag):
            return match

    body = soup.body
    if isinstance(body, Tag):
        return body

    return soup


def remove_noise(container: Tag) -> None:
    for selector in NOISE_SELECTORS:
        for node in container.select(selector):
            node.decompose()

    for node in container.select(
        ".menu, .nav, .navbar, .breadcrumb, .breadcrumbs, .sidebar, .footer, .header"
    ):
        node.decompose()


def extract_blocks(container: Tag) -> list[dict[str, str]]:
    blocks: list[dict[str, str]] = []
    current_section = ""

    for node in container.find_all(TEXT_TAGS):
        if not isinstance(node, Tag):
            continue

        text = normalize_whitespace(node.get_text(" ", strip=True))
        if not text:
            continue

        if node.name in {"h1", "h2", "h3", "h4"}:
            current_section = text
            continue

        blocks.append(
            {
                "section": current_section,
                "text": text,
            }
        )

    return blocks


def extract_links(container: Tag, base_url: str) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    links: list[dict[str, str]] = []

    for link in container.find_all("a", href=True):
        href = normalize_whitespace(link.get("href", ""))
        text = normalize_whitespace(link.get_text(" ", strip=True))
        if not href:
            continue

        absolute_url = urljoin(base_url, href)
        item = (text, absolute_url)
        if item in seen:
            continue
        seen.add(item)
        links.append({"text": text, "url": absolute_url})

    return links


def tokenize_query(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", query.lower())
    return [word for word in words if len(word) > 2 and word not in STOPWORDS]


def score_block(block: dict[str, str], query: str, query_tokens: list[str]) -> int:
    haystack = f"{block.get('section', '')} {block['text']}".lower()
    score = 0

    if query and query.lower() in haystack:
        score += 10

    for token in query_tokens:
        if token in haystack:
            score += 3

    if block.get("section"):
        section = block["section"].lower()
        for token in query_tokens:
            if token in section:
                score += 1

    return score


def score_link(link: dict[str, str], query_tokens: list[str]) -> int:
    haystack = f"{link['text']} {link['url']}".lower()
    return sum(1 for token in query_tokens if token in haystack)


def build_result(
    html: str,
    source_url: str,
    query: str,
    top: int,
) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.find("title")
    title = normalize_whitespace(title_node.get_text(" ", strip=True)) if title_node else ""

    main_content = get_main_content(soup)
    main_clone = BeautifulSoup(str(main_content), "html.parser")
    container = get_main_content(main_clone)
    remove_noise(container)

    blocks = extract_blocks(container)
    links = extract_links(container, source_url)
    query_tokens = tokenize_query(query)

    scored_blocks = [
        {
            **block,
            "score": score_block(block, query, query_tokens),
        }
        for block in blocks
    ]
    scored_links = [
        {
            **link,
            "score": score_link(link, query_tokens),
        }
        for link in links
    ]

    if query_tokens:
        scored_blocks.sort(
            key=lambda item: (item["score"], len(item["text"])),
            reverse=True,
        )
        scored_links.sort(
            key=lambda item: (item["score"], len(item["text"])),
            reverse=True,
        )

    return {
        "url": source_url,
        "title": title,
        "query": query,
        "top_matches": scored_blocks[:top],
        "links": scored_links[:top],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch and parse a page on redbuttegarden.org."
    )
    parser.add_argument("--url", required=True, help="Official redbuttegarden.org URL")
    parser.add_argument(
        "--query",
        default="",
        help="Question or keywords used to rank the extracted content",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="Number of content blocks and links to return",
    )
    parser.add_argument(
        "--html-file",
        help="Optional local HTML file to parse instead of making a network request",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    validate_url(args.url)

    html: Optional[str] = None
    if args.html_file:
        with open(args.html_file, "r", encoding="utf-8") as file:
            html = file.read()
    else:
        html = fetch_html(args.url)

    result = build_result(
        html=html,
        source_url=args.url,
        query=args.query,
        top=max(args.top, 1),
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
