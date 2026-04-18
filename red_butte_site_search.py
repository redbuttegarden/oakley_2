import json
import re
from typing import Any, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag
from logging_config import setup_logger


CONCERTS_URL = "https://redbuttegarden.org/concerts/"
CONCERT_FAQ_URL = "https://redbuttegarden.org/concerts/concert-faq/"
CANDIDATE_URLS = (CONCERTS_URL, CONCERT_FAQ_URL)
WAVE_INFO_SELECTOR = ".wave-info"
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
WAVE_LABEL_PATTERN = re.compile(r"\bwave\s+(one|two|1|2)\b", re.IGNORECASE)
WAVE_ALIAS_STOPWORDS = {"concert", "concerts", "wave", "one", "two"}
NOISY_CONCERT_ALIAS_PATTERNS = (
    r"artist .*package",
    r"does not include concert ticket",
    r"ticket purchase disabled",
    r"early on sale",
    r"sold out!?",
    r"rescheduled \d{4} date",
)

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


def extract_wave_label(text: str) -> Optional[str]:
    match = WAVE_LABEL_PATTERN.search(text or "")
    if not match:
        return None

    value = match.group(1).lower()
    if value in {"one", "1"}:
        return "Wave One"
    if value in {"two", "2"}:
        return "Wave Two"
    return None


def normalize_concert_alias(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def is_useful_concert_alias(text: str) -> bool:
    normalized_text = normalize_whitespace(text)
    if not normalized_text:
        return False

    lowered = normalized_text.lower()
    return not any(re.search(pattern, lowered) for pattern in NOISY_CONCERT_ALIAS_PATTERNS)


def extract_json_ld_name(script_tag: Tag) -> Optional[str]:
    raw_text = script_tag.string or script_tag.get_text(" ", strip=True)
    if not raw_text:
        return None

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError:
        return None

    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and item.get("name"):
                return normalize_whitespace(str(item["name"]))
        return None

    if isinstance(payload, dict) and payload.get("name"):
        return normalize_whitespace(str(payload["name"]))

    return None


def extract_concert_aliases(
    concert_wrapper: Tag,
    concert_container: Tag,
) -> list[str]:
    aliases: list[str] = []
    seen: set[str] = set()

    link = concert_wrapper.find("a", title=True)
    if link:
        link_title = normalize_whitespace(link.get("title", ""))
        link_title = re.sub(r"^Buy link for\s+", "", link_title, flags=re.IGNORECASE)
        if link_title.lower() != "concert" and is_useful_concert_alias(link_title):
            seen.add(link_title)
            aliases.append(link_title)

    band_wrap = concert_wrapper.select_one(".con-band-wrap")
    if isinstance(band_wrap, Tag):
        for heading in band_wrap.find_all("h3"):
            heading_text = normalize_whitespace(heading.get_text(" ", strip=True))
            if heading_text and heading_text not in seen:
                seen.add(heading_text)
                aliases.append(heading_text)

        for paragraph in band_wrap.find_all("p"):
            paragraph_text = normalize_whitespace(paragraph.get_text(" ", strip=True))
            if (
                paragraph_text
                and paragraph_text not in seen
                and is_useful_concert_alias(paragraph_text)
            ):
                seen.add(paragraph_text)
                aliases.append(paragraph_text)

    script_tag = concert_container.find_next_sibling(
        "script", attrs={"type": "application/ld+json"}
    )
    if isinstance(script_tag, Tag):
        json_ld_name = extract_json_ld_name(script_tag)
        if json_ld_name and json_ld_name not in seen and is_useful_concert_alias(json_ld_name):
            seen.add(json_ld_name)
            aliases.append(json_ld_name)

    return aliases


def choose_concert_display_name(aliases: list[str]) -> str:
    if not aliases:
        return ""

    for alias in aliases:
        lowered = alias.lower()
        if " with " in lowered or " and " in lowered or "+" in alias:
            return alias

    return aliases[0]


def find_wave_concert_container(wave_info: Tag) -> Optional[Tag]:
    sibling = wave_info.next_sibling
    while sibling is not None:
        if isinstance(sibling, Tag):
            if sibling.select_one(WAVE_INFO_SELECTOR):
                return None
            if sibling.select_one(".concertwrapper"):
                return sibling
        sibling = sibling.next_sibling
    return None


def extract_concert_wave_data(
    html: str,
    source_url: str = CONCERTS_URL,
) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.find("title")
    title = (
        normalize_whitespace(title_node.get_text(" ", strip=True))
        if title_node
        else ""
    )

    main_content = get_main_content(soup)
    wave_sections: list[dict[str, Any]] = []
    concerts: list[dict[str, Any]] = []

    for wave_info in main_content.select(WAVE_INFO_SELECTOR):
        section_texts = [
            normalize_whitespace(node.get_text(" ", strip=True))
            for node in wave_info.find_all(["p", "h1", "h2", "h3", "h4"])
        ]
        if not section_texts:
            continue

        wave_label = extract_wave_label(section_texts[0])
        if not wave_label:
            continue

        section_summary = section_texts[0]
        sales_info = section_texts[1] if len(section_texts) > 1 else ""
        concerts_container = find_wave_concert_container(wave_info)
        section_concerts: list[dict[str, Any]] = []

        if concerts_container is not None:
            for child in concerts_container.find_all(class_="concertwrapper"):
                if not isinstance(child, Tag):
                    continue

                container = child.parent if isinstance(child.parent, Tag) else child
                aliases = extract_concert_aliases(child, container)
                display_name = choose_concert_display_name(aliases)
                if not display_name:
                    continue

                concert_entry = {
                    "name": display_name,
                    "aliases": aliases,
                    "wave": wave_label,
                }
                concerts.append(concert_entry)
                section_concerts.append(concert_entry)

        wave_sections.append(
            {
                "wave": wave_label,
                "summary": section_summary,
                "sales_info": sales_info,
                "concerts": section_concerts,
            }
        )

    return {
        "url": source_url,
        "title": title,
        "wave_sections": wave_sections,
        "concerts": concerts,
    }


def fetch_concert_wave_data(
    request_get=requests.get,
) -> Optional[dict[str, Any]]:
    try:
        html = fetch_page(CONCERTS_URL, request_get=request_get)
    except Exception as exc:
        logger.warning("Official site wave lookup failed to fetch concerts page: %s", exc)
        return None

    wave_data = extract_concert_wave_data(html, source_url=CONCERTS_URL)
    logger.info(
        "Official site wave lookup parsed %s wave sections and %s concerts",
        len(wave_data["wave_sections"]),
        len(wave_data["concerts"]),
    )
    return wave_data


def find_wave_section(
    wave_data: dict[str, Any],
    wave_label: str,
) -> Optional[dict[str, Any]]:
    for section in wave_data.get("wave_sections", []):
        if section.get("wave") == wave_label:
            return section
    return None


def score_wave_concert_match(query: str, aliases: list[str]) -> int:
    normalized_query = normalize_concert_alias(query)
    query_tokens = {
        token
        for token in normalized_query.split()
        if len(token) > 2 and token not in WAVE_ALIAS_STOPWORDS
    }
    best_score = 0

    for alias in aliases:
        normalized_alias = normalize_concert_alias(alias)
        alias_tokens = {
            token
            for token in normalized_alias.split()
            if len(token) > 2 and token not in WAVE_ALIAS_STOPWORDS
        }
        score = 0

        if normalized_alias and normalized_alias in normalized_query:
            score += 10
        if normalized_query and normalized_query in normalized_alias:
            score += 10

        score += 3 * len(query_tokens & alias_tokens)
        best_score = max(best_score, score)

    return best_score


def find_concert_wave_match(
    query: str,
    wave_data: dict[str, Any],
) -> Optional[dict[str, Any]]:
    scored_items = sorted(
        (
            {
                "concert": concert,
                "score": score_wave_concert_match(query, concert.get("aliases", [])),
            }
            for concert in wave_data.get("concerts", [])
        ),
        key=lambda item: item["score"],
        reverse=True,
    )

    if not scored_items or scored_items[0]["score"] < 6:
        return None

    top_item = scored_items[0]
    second_score = scored_items[1]["score"] if len(scored_items) > 1 else 0
    if top_item["score"] < second_score + 2:
        return None

    logger.info(
        "Official site wave lookup matched concert '%s' with score %s",
        top_item["concert"]["name"],
        top_item["score"],
    )
    return top_item["concert"]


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
