import re
from typing import Any, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag
from logging_config import setup_logger


CONCERTS_URL = "https://redbuttegarden.org/concerts/"
CONCERT_FAQ_URL = "https://redbuttegarden.org/concerts/concert-faq/"
CANDIDATE_URLS = (CONCERTS_URL, CONCERT_FAQ_URL)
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
MIN_RELEVANCE_SCORE = 4
MONTH_PATTERN = (
    r"january|february|march|april|may|june|july|august|"
    r"september|october|november|december"
)
WEEKDAY_PATTERN = r"monday|tuesday|wednesday|thursday|friday|saturday|sunday"
TIME_PATTERN = r"\b\d{1,2}:\d{2}\s*(?:am|pm)\b|\b\d{1,2}\s*(?:am|pm)\b|mountain time|mdt|mst"

logger = setup_logger(__name__)


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def tokenize_query(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", query.lower())
    return [word for word in words if len(word) > 2 and word not in STOPWORDS]


def query_requests_schedule(query: str) -> bool:
    normalized_query = query.lower()
    return any(
        token in normalized_query
        for token in ("when", "date", "time", "start", "begin", "begins")
    )


def text_has_schedule_cues(text: str) -> bool:
    normalized_text = text.lower()
    return bool(
        re.search(MONTH_PATTERN, normalized_text)
        or re.search(WEEKDAY_PATTERN, normalized_text)
        or re.search(TIME_PATTERN, normalized_text)
        or re.search(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", normalized_text)
    )


def text_looks_like_question(text: str) -> bool:
    normalized_text = text.strip().lower()
    return normalized_text.endswith("?") or normalized_text.startswith(
        ("how ", "what ", "when ", "where ", "do ", "does ", "can ")
    )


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

        blocks.append({"section": current_section, "text": text})

    return blocks


def score_block(
    block: dict[str, str],
    query: str,
    query_tokens: list[str],
    source_url: str,
) -> int:
    haystack = f"{block.get('section', '')} {block['text']}".lower()
    score = 0
    asks_for_schedule = query_requests_schedule(query)
    has_schedule_cues = text_has_schedule_cues(block["text"])

    if query and query.lower() in haystack:
        score += 10

    for token in query_tokens:
        if token in haystack:
            score += 3

    if "pre-sale" in haystack or "presale" in haystack:
        score += 2
    if "on sale" in haystack or "on-sale" in haystack:
        score += 2
    if "member" in haystack:
        score += 1
    if asks_for_schedule and has_schedule_cues:
        score += 8
    if asks_for_schedule and text_looks_like_question(block["text"]) and not has_schedule_cues:
        score -= 6
    if asks_for_schedule and "concert-faq" in source_url and not has_schedule_cues:
        score -= 4
    if asks_for_schedule and source_url.rstrip("/") == CONCERTS_URL.rstrip("/") and has_schedule_cues:
        score += 3

    return score


def extract_links(container: Tag, base_url: str) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for link in container.find_all("a", href=True):
        text = normalize_whitespace(link.get_text(" ", strip=True))
        url = urljoin(base_url, normalize_whitespace(link["href"]))
        item = (text, url)
        if item in seen:
            continue
        seen.add(item)
        links.append({"text": text, "url": url})

    return links


def parse_page(
    html: str,
    source_url: str,
    query: str,
) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.find("title")
    title = (
        normalize_whitespace(title_node.get_text(" ", strip=True))
        if title_node
        else ""
    )

    main_content = get_main_content(soup)
    main_clone = BeautifulSoup(str(main_content), "html.parser")
    container = get_main_content(main_clone)
    remove_noise(container)

    query_tokens = tokenize_query(query)
    blocks = [
        {
            **block,
            "score": score_block(block, query, query_tokens, source_url),
        }
        for block in extract_blocks(container)
    ]
    blocks.sort(key=lambda item: (item["score"], len(item["text"])), reverse=True)

    links = extract_links(container, source_url)

    return {
        "url": source_url,
        "title": title,
        "top_matches": blocks,
        "links": links,
    }


def fetch_page(url: str, request_get=requests.get) -> str:
    logger.info("Official site search fetching page: %s", url)
    response = request_get(
        url,
        timeout=20.0,
        headers={"User-Agent": "oakley-red-butte-site-search/1.0"},
    )
    response.raise_for_status()
    return response.text


def find_best_site_match(
    query: str,
    candidate_urls: tuple[str, ...] = CANDIDATE_URLS,
    request_get=requests.get,
) -> Optional[dict[str, Any]]:
    best_result: Optional[dict[str, Any]] = None

    for url in candidate_urls:
        page = parse_page(fetch_page(url, request_get=request_get), url, query)
        if not page["top_matches"]:
            logger.info("Official site search found no text blocks for page: %s", url)
            continue

        top_match = page["top_matches"][0]
        logger.info(
            "Official site search top match for %s scored %s: %s",
            url,
            top_match["score"],
            top_match["text"],
        )
        if top_match["score"] < MIN_RELEVANCE_SCORE:
            continue

        if best_result is None or top_match["score"] > best_result["top_matches"][0]["score"]:
            best_result = page

    if best_result is None:
        logger.info("Official site search found no relevant match for query: %s", query)
        return None

    logger.info(
        "Official site search selected page %s with score %s",
        best_result["url"],
        best_result["top_matches"][0]["score"],
    )

    return best_result
