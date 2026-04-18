from datetime import datetime
from html import escape
import json
import os
import re
from typing import Any, Optional
from uuid import UUID

import boto3
import instructor
import openai
from atomic_agents import AtomicAgent, BasicChatInputSchema, AgentConfig
from atomic_agents.context import (
    ChatHistory,
    SystemPromptGenerator,
    BaseDynamicContextProvider,
)
from instructor.exceptions import InstructorRetryException

from chatbot_schemas import CustomOutputSchema, ConcertInfoOutputSchema
from embedding_utils import get_embedding, cosine_similarity
from red_butte_site_search import (
    extract_wave_label,
    fetch_concert_wave_data,
    find_best_site_match,
    find_concert_wave_match,
    find_wave_section,
)

from tools.get_concert_events_from_cache import (
    ConcertCacheSearchTool,
    ConcertCacheSearchToolConfig,
    ConcertCacheToolInputSchema,
    ConcertCacheSearchToolOutputSchema,
    get_concert_cache_refreshed_at,
    get_upcoming_concerts,
    load_concert_cache,
    normalize_concert,
)
from tools.get_red_butte_garden_events import (
    GardenEventSearchTool,
    GardenEventSearchToolConfig,
    GardenEventSearchToolInputSchema,
    GardenEventSearchToolOutputSchema,
)
from tools.get_red_butte_plants import (
    PlantKnowledgeSearchTool,
    PlantKnowledgeSearchToolConfig,
    PlantKnowledgeSearchToolInputSchema,
    PlantKnowledgeSearchToolOutputSchema,
)
from tools.refresh_concert_cache import (
    RefreshConcertCacheTool,
    RefreshConcertCacheToolConfig,
    RefreshConcertCacheToolInputSchema,
    RefreshConcertCacheToolOutputSchema,
)
from logging_config import setup_logger

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table("ChatbotMemory")

FAQ_SIMILARITY_THRESHOLD = 0.4
CONCERT_FAQ_SOURCE_URL = "https://redbuttegarden.org/concerts/concert-faq/"
FAQ_MATCH_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "at",
    "but",
    "by",
    "can",
    "do",
    "for",
    "from",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "my",
    "of",
    "on",
    "or",
    "the",
    "to",
    "we",
    "what",
    "when",
    "where",
    "with",
    "you",
}

logger = setup_logger(__name__)



class ConcertCacheSearchResultsProvider(BaseDynamicContextProvider):
    def __init__(
        self, title: str, search_results: ConcertCacheSearchToolOutputSchema | Exception
    ):
        super().__init__(title=title)
        self.search_results = search_results

    def get_info(self) -> str:
        return f"{self.title}: {self.search_results}"


class ConcertCacheRefreshStatusProvider(BaseDynamicContextProvider):
    def __init__(self, title: str, refresh_status: RefreshConcertCacheToolOutputSchema):
        super().__init__(title=title)
        self.refresh_status = refresh_status

    def get_info(self) -> str:
        return f"{self.title}: {self.refresh_status}"


class StructuredSearchResultsProvider(BaseDynamicContextProvider):
    def __init__(self, title: str, payload: Any):
        super().__init__(title=title)
        self.payload = payload

    def get_info(self) -> str:
        if isinstance(self.payload, Exception):
            return f"{self.title}: {self.payload}"

        if hasattr(self.payload, "model_dump_json"):
            return f"{self.title}: {self.payload.model_dump_json()}"

        return f"{self.title}: {self.payload}"


UPCOMING_CONCERT_PATTERNS = (
    r"\bnext concert\b",
    r"\bnext show\b",
    r"\bupcoming concert\b",
    r"\bupcoming concerts\b",
    r"\bupcoming show\b",
    r"\bcoming up\b",
    r"\bconcerts? (?:are|is) coming up\b",
)

UPCOMING_CONCERT_CONTINUATION_PATTERNS = (
    r"\bafter that\b",
    r"\bafter this\b",
    r"\bwhat other concerts\b",
    r"\bwhat else is coming up\b",
    r"\bwhat else is on the schedule\b",
    r"\bwhat concerts are coming up after\b",
    r"\bwhat shows are coming up after\b",
    r"\bother concerts\b",
)

CONCERT_TIMING_PATTERNS = (
    r"\bwhen is\b",
    r"\bwhat time is\b",
    r"\bwhen does\b",
    r"\bwhat time does\b",
    r"\bdoors open\b",
    r"\bshow starts?\b",
    r"\bstart time\b",
    r"\bplaying\b",
)

CONCERT_TICKET_PURCHASE_PATTERNS = (
    r"\bhow do i buy\b",
    r"\bwhere can i buy\b",
    r"\bwhere do i buy\b",
    r"\bbuy tickets?\b",
    r"\bpurchase tickets?\b",
    r"\bget tickets?\b",
    r"\bwhere.*tickets?\b",
)

CONCERT_CACHE_RELEVANT_PATTERNS = (
    *UPCOMING_CONCERT_PATTERNS,
    *CONCERT_TIMING_PATTERNS,
    r"\bconcert\b",
    r"\bconcerts\b",
    r"\bshow\b",
    r"\bticket\b",
    r"\btickets\b",
    r"\bsold out\b",
    r"\bpresale\b",
    r"\blineup\b",
)

CONCERT_SALES_SITE_LOOKUP_PATTERNS = (
    r"\bmember (?:pre-?sale)\b",
    r"\bpre-?sale\b",
    r"\bpublic on-?sale\b",
    r"\bpublic sale\b",
    r"\bon-?sale\b",
    r"\btickets? (?:go|are) on sale\b",
    r"\bwhen .*tickets? (?:go|are) on sale\b",
    r"\bwhen .*member .*pre-?sale\b",
)

CONCERT_WAVE_PATTERNS = (
    r"\bwave one\b",
    r"\bwave two\b",
    r"\bwave 1\b",
    r"\bwave 2\b",
    r"\bwhich wave\b",
    r"\bwhat wave\b",
    r"\bpart of wave\b",
    r"\bconcerts? .*belong to .*wave\b",
    r"\bconcerts? .*in .*wave\b",
    r"\bwave .*concerts?\b",
)

CONCERT_WAVE_LIST_PATTERNS = (
    r"\bwhich concerts?\b",
    r"\bwhat concerts?\b",
    r"\blist\b",
    r"\bwho is in\b",
    r"\bpart of\b",
    r"\bconcerts? .*belong to\b",
    r"\bconcerts? .*are in\b",
    r"\bwave one concerts?\b",
    r"\bwave two concerts?\b",
    r"\bwave 1 concerts?\b",
    r"\bwave 2 concerts?\b",
)

CONCERT_FAQ_POLICY_PATTERNS = (
    r"\bparking\b",
    r"\bpark\b",
    r"\bre-?entry\b",
    r"\bchair\b",
    r"\bblanket\b",
    r"\baccessib",
    r"\bada\b",
    r"\bwheelchair\b",
    r"\bfood\b",
    r"\bbeverage\b",
    r"\bdrink\b",
    r"\bwater\b",
    r"\bbring\b",
    r"\bcamera\b",
    r"\bphoto",
    r"\bvideo\b",
    r"\bchildren\b",
    r"\bkids\b",
    r"\bweather\b",
    r"\brain\b",
    r"\bservice animal\b",
    r"\bservice dog\b",
    r"\bpet\b",
    r"\bbike\b",
    r"\bbicycle\b",
    r"\bsmok",
    r"\bvap",
    r"\bday[- ]of[- ]show\b",
    r"\bthird party\b",
    r"\breseller\b",
    r"\bbroker\b",
    r"\bfan club\b",
    r"\bline\b",
    r"\bqueue\b",
    r"\bcapacity\b",
    r"\bimproper conduct\b",
    r"\bdisruptive\b",
)

GARDEN_EVENT_PATTERNS = (
    r"\bevents?\b",
    r"\bclass(?:es)?\b",
    r"\bworkshop(?:s)?\b",
    r"\blecture(?:s)?\b",
    r"\bfestival(?:s)?\b",
    r"\bcamp(?:s)?\b",
    r"\bmember night\b",
    r"\bplant sale\b",
    r"\bexhibit(?:ion)?\b",
)

PLANT_REQUEST_PATTERNS = (
    r"\bplant(?:s)?\b",
    r"\bspecies\b",
    r"\bbloom(?:ing)?\b",
    r"\bflower(?:s|ing)?\b",
    r"\btree(?:s)?\b",
    r"\bshrub(?:s)?\b",
    r"\bgenus\b",
    r"\bfamily\b",
    r"\bcollection(?:s)?\b",
    r"\bplant id\b",
    r"\bnative plant(?:s)?\b",
    r"\bdeer resistant\b",
    r"\brabbit resistant\b",
    r"\bbee friendly\b",
    r"\bpollinator\b",
    r"\bwaterwise\b",
    r"\bwater-wise\b",
    r"\bexposure\b",
)


def is_upcoming_concert_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if "non-concert" in normalized_input or "non concert" in normalized_input:
        return False
    if "event" in normalized_input and "concert" not in normalized_input and "show" not in normalized_input:
        return False
    return any(re.search(pattern, normalized_input) for pattern in UPCOMING_CONCERT_PATTERNS)


def is_upcoming_concert_continuation_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return any(
        re.search(pattern, normalized_input)
        for pattern in UPCOMING_CONCERT_CONTINUATION_PATTERNS
    )


def is_concert_timing_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return any(re.search(pattern, normalized_input) for pattern in CONCERT_TIMING_PATTERNS)


def is_concert_cache_relevant_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if "non-concert" in normalized_input or "non concert" in normalized_input:
        return False
    if "event" in normalized_input and "concert" not in normalized_input and "show" not in normalized_input:
        return False
    return any(re.search(pattern, normalized_input) for pattern in CONCERT_CACHE_RELEVANT_PATTERNS)


def is_concert_ticket_purchase_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return any(
        re.search(pattern, normalized_input) for pattern in CONCERT_TICKET_PURCHASE_PATTERNS
    )


def is_concert_sales_site_lookup_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return any(
        re.search(pattern, normalized_input)
        for pattern in CONCERT_SALES_SITE_LOOKUP_PATTERNS
    )


def is_concert_faq_policy_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if is_concert_sales_site_lookup_request(user_input) or is_concert_wave_request(
        user_input
    ):
        return False

    return any(
        re.search(pattern, normalized_input)
        for pattern in CONCERT_FAQ_POLICY_PATTERNS
    )


def is_concert_wave_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return any(re.search(pattern, normalized_input) for pattern in CONCERT_WAVE_PATTERNS)


def is_concert_wave_list_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if not is_concert_wave_request(user_input):
        return False

    return any(
        re.search(pattern, normalized_input) for pattern in CONCERT_WAVE_LIST_PATTERNS
    )


def is_garden_event_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if "non-concert" in normalized_input or "non concert" in normalized_input:
        return any(re.search(pattern, normalized_input) for pattern in GARDEN_EVENT_PATTERNS)

    if "concert" in normalized_input or "show" in normalized_input:
        return False

    return any(re.search(pattern, normalized_input) for pattern in GARDEN_EVENT_PATTERNS)


def is_plant_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    if any(re.search(pattern, normalized_input) for pattern in PLANT_REQUEST_PATTERNS):
        return True

    if re.search(r"\b[a-z]{1,4}-\d+\b", normalized_input):
        return True

    match = re.search(r"\b([A-Z][a-z]{2,}) ([a-z][a-z-]{2,})\b", user_input)
    if not match:
        return False

    return match.group(1).lower() not in {
        "can",
        "do",
        "how",
        "tell",
        "what",
        "when",
        "where",
        "which",
    }


def is_bloom_request(user_input: str) -> bool:
    normalized_input = user_input.lower()
    return bool(re.search(r"\bbloom(?:ing)?\b", normalized_input))


def format_concert_date(value) -> str:
    return value.strftime("%B %d, %Y").replace(" 0", " ")


def format_concert_time(value) -> str:
    return value.strftime("%I:%M %p").lstrip("0")


def format_concert_datetime(value: datetime) -> str:
    return value.strftime("%B %d, %Y at %I:%M %p %Z").replace(" 0", " ")


def format_context_datetime(value: datetime) -> str:
    formatted_value = value if value.tzinfo is not None else value.astimezone()
    return formatted_value.strftime("%Y-%m-%d %I:%M %p %Z").replace(" 0", " ")


def normalize_match_text(text: str) -> str:
    normalized_text = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    replacements = {
        "kids": "children",
        "kid": "children",
        "child": "children",
        "park": "parking",
        "parks": "parking",
        "chairs": "chair",
        "blankets": "blanket",
        "smoke": "smoking",
        "smokes": "smoking",
        "vape": "vaping",
        "vapes": "vaping",
        "dog": "animal",
        "dogs": "animal",
        "pets": "animal",
        "photo": "photography",
        "photos": "photography",
        "picture": "photography",
        "pictures": "photography",
    }
    for source, target in replacements.items():
        normalized_text = re.sub(rf"\b{source}\b", target, normalized_text)
    return normalized_text


def tokenize_match_text(text: str) -> set[str]:
    return {
        token
        for token in normalize_match_text(text).split()
        if len(token) > 2 and token not in FAQ_MATCH_STOPWORDS
    }


def render_response_html(response_text: str) -> str:
    url_pattern = re.compile(r"https?://[^\s<>\"]+")
    normalized_text = (response_text or "").strip()
    if not normalized_text:
        return "<p></p>"

    def render_inline(text: str) -> str:
        parts: list[str] = []
        last_end = 0
        for match in url_pattern.finditer(text):
            parts.append(escape(text[last_end:match.start()]))
            url = match.group(0)
            safe_url = escape(url, quote=True)
            parts.append(
                f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer">{safe_url}</a>'
            )
            last_end = match.end()

        parts.append(escape(text[last_end:]))
        return "".join(parts).replace("\n", "<br />")

    paragraphs = re.split(r"\n\s*\n", normalized_text)
    return "".join(f"<p>{render_inline(paragraph)}</p>" for paragraph in paragraphs if paragraph.strip())


def build_ticket_purchase_link(purchase_url: str) -> str:
    safe_url = escape(purchase_url, quote=True)
    return (
        f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer">'
        "official ticket page</a>"
    )


def build_concert_ticket_response(
    search_results: ConcertCacheSearchToolOutputSchema,
) -> dict[str, str | list[str]]:
    if not search_results.results:
        return {
            "response": "<p>I couldn&apos;t find that concert in the current cache.</p>",
            "suggested_prompts": [
                "What concerts are coming up next?",
                "Can you show me the concert lineup?",
                "Do members get concert presale access?",
            ],
        }

    concert = search_results.results[0]
    response_parts = [
        (
            f"<p>For <strong>{escape(concert.name)}</strong>, the "
            f"{build_ticket_purchase_link(concert.purchaseURL)} is the best place to check tickets.</p>"
        )
    ]
    now = datetime.now(concert.start_time.tzinfo)

    if concert.is_sold_out:
        response_parts.append(
            "<p>The current cache shows this concert as <strong>sold out</strong>.</p>"
        )
    elif (
        concert.status_code == "notOnSale"
        or (concert.on_sale_time is not None and concert.on_sale_time > now)
    ):
        if (
            concert.pre_sale_start_time is not None
            and concert.on_sale_time is not None
            and concert.pre_sale_start_time != concert.on_sale_time
        ):
            response_parts.append(
                f"<p>Tickets are not on sale yet. Member presale starts "
                f"<strong>{format_concert_datetime(concert.pre_sale_start_time)}</strong>, "
                f"and public sales begin <strong>{format_concert_datetime(concert.on_sale_time)}</strong>.</p>"
            )
        elif concert.on_sale_time is not None:
            response_parts.append(
                f"<p>Tickets are not on sale yet. They become available "
                f"<strong>{format_concert_datetime(concert.on_sale_time)}</strong>.</p>"
            )
        else:
            response_parts.append(
                "<p>Tickets are not on sale yet according to the current concert cache.</p>"
            )
    else:
        response_parts.append(
            "<p>The current cache indicates tickets are available now.</p>"
        )

    return {
        "response": "".join(response_parts),
        "suggested_prompts": [
            "When does that concert start?",
            "Is that concert sold out?",
            "What other concerts are coming up?",
        ],
    }


def build_response_payload(
    response_html: str,
    suggested_prompts: list[str],
    messages: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    return {
        "response": response_html,
        "suggested_prompts": suggested_prompts,
        "messages": messages
        or [{"kind": "final", "response": response_html}],
    }


def score_concert_faq_match(user_input: str, faq_item: dict[str, str]) -> int:
    query_tokens = tokenize_match_text(user_input)
    question_tokens = tokenize_match_text(faq_item["question"])
    answer_tokens = tokenize_match_text(faq_item["answer"])
    score = 0

    score += 4 * len(query_tokens & question_tokens)
    score += 1 * len(query_tokens & answer_tokens)

    normalized_query = normalize_match_text(user_input)
    normalized_question = normalize_match_text(faq_item["question"])
    if normalized_question and normalized_question in normalized_query:
        score += 8

    return score


def find_routed_concert_faq(
    user_input: str,
    faq_data: list[dict[str, str]],
) -> Optional[dict[str, str]]:
    if not is_concert_faq_policy_request(user_input):
        return None

    scored_items = sorted(
        (
            {
                "faq": faq_item,
                "score": score_concert_faq_match(user_input, faq_item),
            }
            for faq_item in faq_data
        ),
        key=lambda item: item["score"],
        reverse=True,
    )
    if not scored_items or scored_items[0]["score"] < 4:
        return None

    top_item = scored_items[0]
    second_score = scored_items[1]["score"] if len(scored_items) > 1 else 0
    if top_item["score"] < second_score + 2:
        return None

    return top_item["faq"]


def build_concert_faq_response(
    faq_item: dict[str, str],
) -> dict[str, Any]:
    source_url = escape(CONCERT_FAQ_SOURCE_URL, quote=True)
    response_html = (
        f"<p>According to the <a href=\"{source_url}\" target=\"_blank\" "
        f"rel=\"noopener noreferrer\">Red Butte Garden concert FAQ</a>:</p>"
        f"<p>{escape(faq_item['answer'])}</p>"
    )
    return build_response_payload(
        response_html=response_html,
        suggested_prompts=[
            "What else should I know before the show?",
            "What are the parking rules?",
            "What can I bring to the concert?",
        ],
    )


def build_official_site_lookup_status_message(
    detail: str = "the latest ticket-sale details",
) -> str:
    return (
        f"<p>I&apos;m checking the official Red Butte Garden website for {escape(detail)}. "
        "This may take a little longer.</p>"
    )


def build_concert_sales_site_lookup_response(
    user_input: str,
    site_match: Optional[dict[str, Any]],
) -> dict[str, Any]:
    status_html = build_official_site_lookup_status_message(
        "the latest ticket-sale details"
    )

    if not site_match:
        response_html = (
            "<p>I couldn&apos;t confirm that from the official Red Butte Garden website just now.</p>"
            "<p>Please check the <a href=\"https://redbuttegarden.org/concerts/\" "
            "target=\"_blank\" rel=\"noopener noreferrer\">concerts page</a> for the latest sale timing.</p>"
        )
        return build_response_payload(
            response_html=response_html,
            suggested_prompts=[
                "Where can I find the concert FAQ?",
                "When do public ticket sales begin?",
                "What concerts are coming up?",
            ],
            messages=[
                {"kind": "status", "response": status_html},
                {"kind": "final", "response": response_html},
            ],
        )

    top_matches = [
        match for match in site_match.get("top_matches", []) if match.get("score", 0) > 0
    ]
    primary_match = top_matches[0]
    supporting_match = next(
        (
            match
            for match in top_matches[1:]
            if match["text"] != primary_match["text"]
            and (
                "public" in match["text"].lower()
                or "sale" in match["text"].lower()
                or "pre-sale" in match["text"].lower()
                or "presale" in match["text"].lower()
            )
        ),
        None,
    )

    source_url = escape(site_match["url"], quote=True)
    source_label = escape(site_match.get("title") or "official Red Butte Garden page")
    response_parts = [
        (
            f"<p>I checked the <a href=\"{source_url}\" target=\"_blank\" "
            f"rel=\"noopener noreferrer\">{source_label}</a>.</p>"
        ),
        f"<p>{escape(primary_match['text'])}</p>",
    ]
    if supporting_match:
        response_parts.append(f"<p>{escape(supporting_match['text'])}</p>")

    response_html = "".join(response_parts)
    return build_response_payload(
        response_html=response_html,
        suggested_prompts=[
            "When do public ticket sales begin?",
            "Where can I buy concert tickets?",
            "What concerts are coming up?",
        ],
        messages=[
            {"kind": "status", "response": status_html},
            {"kind": "final", "response": response_html},
        ],
    )


def infer_cache_wave_time_labels() -> dict[str, str]:
    grouped_concerts: dict[str, dict[str, Any]] = {}

    for concert in load_concert_cache():
        normalized_concert = normalize_concert(concert)
        sale_time = normalized_concert.get("preSaleStartTime") or normalized_concert.get(
            "onSaleTime"
        )
        if sale_time is None:
            continue

        key = sale_time.isoformat()
        grouped_concerts.setdefault(
            key,
            {
                "time": sale_time,
                "count": 0,
            },
        )
        grouped_concerts[key]["count"] += 1

    if len(grouped_concerts) < 2:
        return {}

    candidate_groups = sorted(
        grouped_concerts.values(),
        key=lambda item: (-item["count"], item["time"]),
    )[:2]
    ordered_groups = sorted(candidate_groups, key=lambda item: item["time"])

    return {
        ordered_groups[0]["time"].isoformat(): "Wave One",
        ordered_groups[1]["time"].isoformat(): "Wave Two",
    }


def infer_specific_concert_wave_from_cache(
    user_input: str,
    concert_cache_search_tool: ConcertCacheSearchTool,
) -> Optional[dict[str, Any]]:
    if is_concert_wave_list_request(user_input):
        return None

    search_results = concert_cache_search_tool.run(
        ConcertCacheToolInputSchema(name=user_input),
        max_results=1,
    )
    if not search_results.results:
        return None

    concert = search_results.results[0]
    sale_time = concert.pre_sale_start_time or concert.on_sale_time
    if sale_time is None:
        return None

    wave_labels = infer_cache_wave_time_labels()
    wave_label = wave_labels.get(sale_time.isoformat())
    if not wave_label:
        return None

    return {
        "concert": concert,
        "wave": wave_label,
        "sale_time": sale_time,
    }


def build_specific_concert_wave_cache_response(
    cached_match: dict[str, Any],
    site_lookup_attempted: bool = False,
) -> dict[str, Any]:
    concert = cached_match["concert"]
    wave_label = cached_match["wave"]
    sale_time = cached_match["sale_time"]
    prefix = (
        "<p>I couldn&apos;t confirm that on the live concerts page just now, "
        "but the current concert cache indicates:</p>"
        if site_lookup_attempted
        else ""
    )
    response_html = (
        f"{prefix}<p><strong>{escape(concert.name)}</strong> lines up with "
        f"<strong>{wave_label}</strong>.</p>"
        f"<p>Its sale timing in the cache starts "
        f"<strong>{format_concert_datetime(sale_time)}</strong>, which matches that wave.</p>"
    )
    messages = None
    if site_lookup_attempted:
        status_html = build_official_site_lookup_status_message(
            "concert wave information"
        )
        messages = [
            {"kind": "status", "response": status_html},
            {"kind": "final", "response": response_html},
        ]
    return build_response_payload(
        response_html=response_html,
        suggested_prompts=[
            "What other concerts are in that wave?",
            "When do tickets go on sale for that wave?",
            "How do I buy tickets for that concert?",
        ],
        messages=messages,
    )


def build_concert_wave_site_lookup_response(
    user_input: str,
    wave_data: Optional[dict[str, Any]],
) -> dict[str, Any]:
    status_html = build_official_site_lookup_status_message(
        "concert wave information"
    )

    if not wave_data:
        response_html = (
            "<p>I couldn&apos;t confirm the concert wave information from the official Red Butte Garden website just now.</p>"
            "<p>Please check the <a href=\"https://redbuttegarden.org/concerts/\" "
            "target=\"_blank\" rel=\"noopener noreferrer\">concerts page</a> for the latest wave listings.</p>"
        )
        return build_response_payload(
            response_html=response_html,
            suggested_prompts=[
                "Which concerts are in Wave One?",
                "Which concerts are in Wave Two?",
                "When do Wave Two tickets go on sale?",
            ],
            messages=[
                {"kind": "status", "response": status_html},
                {"kind": "final", "response": response_html},
            ],
        )

    source_url = escape(wave_data["url"], quote=True)
    source_label = escape(wave_data.get("title") or "official Red Butte Garden page")
    requested_wave = extract_wave_label(user_input)

    if requested_wave and is_concert_wave_list_request(user_input):
        section = find_wave_section(wave_data, requested_wave)
        if section and section.get("concerts"):
            items = "".join(
                f"<li>{escape(concert['name'])}</li>"
                for concert in section["concerts"]
            )
            response_parts = [
                (
                    f"<p>I checked the <a href=\"{source_url}\" target=\"_blank\" "
                    f"rel=\"noopener noreferrer\">{source_label}</a>.</p>"
                ),
                (
                    f"<p><strong>{requested_wave}</strong> concerts currently listed there are:</p>"
                ),
                f"<ul>{items}</ul>",
            ]
            if section.get("summary"):
                response_parts.append(f"<p>{escape(section['summary'])}</p>")
            if section.get("sales_info"):
                response_parts.append(f"<p>{escape(section['sales_info'])}</p>")

            response_html = "".join(response_parts)
            return build_response_payload(
                response_html=response_html,
                suggested_prompts=[
                    f"What concerts are in {'Wave Two' if requested_wave == 'Wave One' else 'Wave One'}?",
                    "What wave is Grace Potter in?",
                    "When do tickets go on sale for that wave?",
                ],
                messages=[
                    {"kind": "status", "response": status_html},
                    {"kind": "final", "response": response_html},
                ],
            )

    matched_concert = find_concert_wave_match(user_input, wave_data)
    if matched_concert:
        section = find_wave_section(wave_data, matched_concert["wave"])
        response_parts = [
            (
                f"<p>I checked the <a href=\"{source_url}\" target=\"_blank\" "
                f"rel=\"noopener noreferrer\">{source_label}</a>.</p>"
            ),
            (
                f"<p><strong>{escape(matched_concert['name'])}</strong> is listed in "
                f"<strong>{matched_concert['wave']}</strong>.</p>"
            ),
        ]
        if section and section.get("sales_info"):
            response_parts.append(f"<p>{escape(section['sales_info'])}</p>")

        response_html = "".join(response_parts)
        return build_response_payload(
            response_html=response_html,
            suggested_prompts=[
                f"What other concerts are in {matched_concert['wave']}?",
                "When do tickets go on sale for that wave?",
                "How do I buy tickets for that concert?",
            ],
            messages=[
                {"kind": "status", "response": status_html},
                {"kind": "final", "response": response_html},
            ],
        )

    if requested_wave:
        section = find_wave_section(wave_data, requested_wave)
        if section and (section.get("summary") or section.get("sales_info")):
            response_parts = [
                (
                    f"<p>I checked the <a href=\"{source_url}\" target=\"_blank\" "
                    f"rel=\"noopener noreferrer\">{source_label}</a>.</p>"
                )
            ]
            if section.get("summary"):
                response_parts.append(f"<p>{escape(section['summary'])}</p>")
            if section.get("sales_info"):
                response_parts.append(f"<p>{escape(section['sales_info'])}</p>")

            response_html = "".join(response_parts)
            return build_response_payload(
                response_html=response_html,
                suggested_prompts=[
                    f"What concerts are in {requested_wave}?",
                    "What wave is Grace Potter in?",
                    "When do tickets go on sale for that wave?",
                ],
                messages=[
                    {"kind": "status", "response": status_html},
                    {"kind": "final", "response": response_html},
                ],
            )

    response_html = (
        f"<p>I checked the <a href=\"{source_url}\" target=\"_blank\" "
        f"rel=\"noopener noreferrer\">{source_label}</a>, but I couldn&apos;t confidently match that question to one of the concert wave listings.</p>"
    )
    return build_response_payload(
        response_html=response_html,
        suggested_prompts=[
            "Which concerts are in Wave One?",
            "Which concerts are in Wave Two?",
            "What wave is Grace Potter in?",
        ],
        messages=[
            {"kind": "status", "response": status_html},
            {"kind": "final", "response": response_html},
        ],
    )


def maybe_refresh_concert_cache(
    user_input: str,
    refresh_tool: Optional[RefreshConcertCacheTool] = None,
) -> Optional[RefreshConcertCacheToolOutputSchema]:
    if not is_concert_cache_relevant_request(user_input):
        return None

    logger.info("Tool route: refresh_concert_cache")
    tool = refresh_tool or RefreshConcertCacheTool(
        config=RefreshConcertCacheToolConfig()
    )
    refresh_input = RefreshConcertCacheToolInputSchema(reason=user_input)
    return tool.run(refresh_input)


def build_upcoming_concert_response(
    search_results: ConcertCacheSearchToolOutputSchema,
    start_index: int = 0,
) -> dict[str, str | list[str]]:
    if not search_results.results:
        return {
            "response": "<p>I couldn&apos;t find any upcoming concerts in the current cache.</p>",
            "suggested_prompts": [
                "What concerts are happening this summer?",
                "How do I buy concert tickets?",
                "Do members get concert presale access?",
            ],
        }

    if start_index < 0:
        start_index = 0

    if start_index >= len(search_results.results):
        return {
            "response": "<p>I couldn&apos;t find any later upcoming concerts in the current cache after that one.</p>",
            "suggested_prompts": [
                "Can you show me the full concert lineup?",
                "How do I buy tickets for that show?",
                "Are there any member presale dates coming up?",
            ],
        }

    next_concert = search_results.results[start_index]
    is_follow_up = start_index > 0
    intro_text = (
        "After that, the next listed concert at Red Butte Garden is "
        if is_follow_up
        else "The next listed concert at Red Butte Garden is "
    )
    response_html = (
        f"<p>{intro_text}"
        f"<strong>{escape(next_concert.name)}</strong> on "
        f"<strong>{format_concert_date(next_concert.start_time)}</strong>.</p>"
        f"<p>Doors open at {format_concert_time(next_concert.doors_open_time)} and the show starts at "
        f"{format_concert_time(next_concert.start_time)}.</p>"
    )

    return {
        "response": response_html,
        "suggested_prompts": [
            "What other concerts are coming up after that?",
            "Is that concert sold out?",
            "How do I buy tickets for that show?",
        ],
    }


def build_concert_timing_response(
    search_results: ConcertCacheSearchToolOutputSchema,
) -> dict[str, str | list[str]]:
    if not search_results.results:
        return {
            "response": "<p>I couldn&apos;t find that concert in the current cache.</p>",
            "suggested_prompts": [
                "What concerts are coming up next?",
                "Can you show me the concert lineup?",
                "How do I buy concert tickets?",
            ],
        }

    concert = search_results.results[0]
    response_html = (
        f"<p><strong>{escape(concert.name)}</strong> is scheduled for "
        f"<strong>{format_concert_date(concert.start_time)}</strong>.</p>"
        f"<p>Doors open at {format_concert_time(concert.doors_open_time)} and the show starts at "
        f"{format_concert_time(concert.start_time)}.</p>"
    )

    return {
        "response": response_html,
        "suggested_prompts": [
            "Is that concert sold out?",
            "Who is performing at that show?",
            "What other concerts are coming up?",
        ],
    }


def get_latest_assistant_message_text(history: ChatHistory) -> Optional[str]:
    for message in reversed(history.get_history()):
        if message.get("role") != "assistant":
            continue

        for content_item in message.get("content", []):
            try:
                parsed_item = json.loads(content_item)
            except (TypeError, json.JSONDecodeError):
                continue

            chat_message = parsed_item.get("chat_message")
            if chat_message:
                return chat_message

    return None


def get_last_upcoming_concert_name_from_history(history: ChatHistory) -> Optional[str]:
    assistant_message = get_latest_assistant_message_text(history)
    if not assistant_message:
        return None

    match = re.search(
        r"(?:After that, )?the next listed concert at Red Butte Garden is (.+?) on ",
        assistant_message,
        flags=re.IGNORECASE,
    )
    if not match:
        return None

    return match.group(1).strip()


def store_deterministic_turn(
    session_uuid: UUID,
    history: ChatHistory,
    user_input: str,
    response_text: str,
    suggested_prompts: list[str],
) -> None:
    history.add_message("user", BasicChatInputSchema(chat_message=user_input))
    history.add_message(
        "assistant",
        CustomOutputSchema(
            chat_message=response_text,
            suggested_user_prompts=suggested_prompts,
        ),
    )
    save_user_history(session_uuid, history)


def find_most_relevant_faq(
    user_input: str,
    faq_data: list[dict[str, str]],
    similarity_threshold: float = FAQ_SIMILARITY_THRESHOLD,
) -> Optional[dict[str, str]]:
    """
    Given a user input and a list of FAQ data, find the most relevant FAQ item and return it.
    :param similarity_threshold: Threshold for similarity between user input and FAQ data
    :param user_input: String input from the user
    :param faq_data: List representing JSON object of FAQ data
    :return: Best matching FAQ item, or None if no match is found
    """
    user_embedding = get_embedding(user_input)
    most_similar_question = None
    max_similarity = -1
    best_faq = None

    if user_embedding is None:
        return None

    for faq in faq_data:
        faq_embedding = faq["embedding"]
        similarity = cosine_similarity(user_embedding, faq_embedding)

        if similarity > max_similarity:
            most_similar_question = faq["question"]
            max_similarity = similarity
            best_faq = faq

    logger.info(
        f"Similarity between user input and most similar FAQ: {most_similar_question}: {max_similarity}"
    )

    if max_similarity < similarity_threshold:
        return None

    return best_faq


def load_user_history(session_uuid: UUID) -> ChatHistory:
    """
    Load the user's chat history from DynamoDB.
    :param session_uuid: UUID for tracking a unique end-user session.
    :return: List of chat messages, or None if not found
    """
    history = ChatHistory(
        max_messages=10
    )  # Use a low number here to reduce token cost of model reasoning
    response = table.get_item(Key={"session_uuid": session_uuid})
    serialized_history = response.get("Item", {}).get("history", None)

    if serialized_history:
        history.load(serialized_history)
        return history
    else:
        return history


def save_user_history(session_uuid: UUID, history: ChatHistory) -> None:
    """
    Save the user's chat history to DynamoDB.
    :param session_uuid: UUID for tracking a unique end-user session.
    :param history: Chat history to save
    """
    table.put_item(Item={"session_uuid": session_uuid, "history": history.dump()})


def load_faq_data(faq_file_path: str) -> list:
    """
    Load the cache of FAQ data from a JSON file.
    :param faq_file_path: File path to the FAQ JSON file
    :return: List representing JSON object of FAQ data
    """
    with open(faq_file_path) as f:
        faq_data = json.load(f)
    return faq_data


def get_response(user_input: str, session_uuid: UUID) -> dict[str, Any]:
    """
    Given a user input, return a response from the chatbot.
    :param session_uuid: UUID for tracking a unique end-user session.
    :param user_input: Text input from the user
    :return: String response from the chatbot
    """
    # History setup
    history: ChatHistory = load_user_history(session_uuid)
    print("User history:", history.get_history())

    # Initialize the ConcertCacheSearchTool
    concert_cache_search_tool = ConcertCacheSearchTool(
        config=ConcertCacheSearchToolConfig(max_results=5)
    )
    garden_event_search_tool = GardenEventSearchTool(
        config=GardenEventSearchToolConfig(max_results=5)
    )
    plant_knowledge_search_tool = PlantKnowledgeSearchTool(
        config=PlantKnowledgeSearchToolConfig(max_results=5)
    )
    refresh_concert_cache_tool = RefreshConcertCacheTool(
        config=RefreshConcertCacheToolConfig()
    )
    search_results_provider = ConcertCacheSearchResultsProvider(
        "Concert Info Search Results",
        ConcertCacheSearchToolOutputSchema(results=[]),
    )
    refresh_status_provider: Optional[ConcertCacheRefreshStatusProvider] = None
    garden_event_results_provider: Optional[StructuredSearchResultsProvider] = None
    plant_knowledge_results_provider: Optional[StructuredSearchResultsProvider] = None

    refresh_status = maybe_refresh_concert_cache(
        user_input,
        refresh_tool=refresh_concert_cache_tool,
    )
    if refresh_status:
        refresh_status_provider = ConcertCacheRefreshStatusProvider(
            "Concert Cache Refresh Status",
            refresh_status,
        )

    input_schema = BasicChatInputSchema(chat_message=user_input)
    if is_concert_sales_site_lookup_request(user_input):
        logger.info("Tool route: official_red_butte_site_lookup")
        try:
            site_match = find_best_site_match(user_input)
        except Exception as e:
            logger.warning(f"Official Red Butte site lookup failed: {e}")
            site_match = None
        return build_concert_sales_site_lookup_response(user_input, site_match)

    if is_concert_wave_request(user_input):
        logger.info("Tool route: official_red_butte_wave_lookup")
        wave_data = fetch_concert_wave_data()
        if wave_data:
            wave_response = build_concert_wave_site_lookup_response(
                user_input, wave_data
            )
            final_message = next(
                (
                    message["response"]
                    for message in wave_response.get("messages", [])
                    if message.get("kind") == "final"
                ),
                "",
            )
            if "couldn&apos;t confidently match" not in final_message:
                return wave_response

        logger.info("Tool route: cache_wave_fallback")
        cached_wave_match = infer_specific_concert_wave_from_cache(
            user_input,
            concert_cache_search_tool=concert_cache_search_tool,
        )
        if cached_wave_match:
            return build_specific_concert_wave_cache_response(
                cached_wave_match,
                site_lookup_attempted=True,
            )
        return build_concert_wave_site_lookup_response(user_input, wave_data)

    faq_data: list = load_faq_data("cache/faq_cache_with_embeddings.json")
    routed_faq = find_routed_concert_faq(user_input, faq_data)
    if routed_faq:
        logger.info(
            "Tool route: deterministic_concert_faq matched '%s'",
            routed_faq["question"],
        )
        return build_concert_faq_response(routed_faq)

    if is_garden_event_request(user_input):
        logger.info("Tool route: garden_event_search")
        try:
            garden_event_results = garden_event_search_tool.run(
                GardenEventSearchToolInputSchema(query=user_input)
            )
            garden_event_results_provider = StructuredSearchResultsProvider(
                "Garden Event Search Results",
                garden_event_results,
            )
        except Exception as e:
            logger.warning(f"Garden event search failed: {e}")
            garden_event_results_provider = StructuredSearchResultsProvider(
                "Garden Event Search Results",
                e,
            )

    if is_plant_request(user_input):
        logger.info("Tool route: plants_search")
        try:
            plant_search_results = plant_knowledge_search_tool.run(
                PlantKnowledgeSearchToolInputSchema(
                    query=user_input if not is_bloom_request(user_input) else "",
                    in_bloom=is_bloom_request(user_input),
                )
            )
            plant_knowledge_results_provider = StructuredSearchResultsProvider(
                "Plants App Search Results",
                plant_search_results,
            )
        except Exception as e:
            logger.warning(f"Plants search failed: {e}")
            plant_knowledge_results_provider = StructuredSearchResultsProvider(
                "Plants App Search Results",
                e,
            )

    client = instructor.from_openai(openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY")))

    if is_upcoming_concert_request(user_input):
        logger.info("Tool route: upcoming_concert_cache_lookup")
        try:
            search_results = get_upcoming_concerts(max_results=5)
            logger.info(f"Upcoming concert cache search results: {search_results}")
            start_index = 0
            if is_upcoming_concert_continuation_request(user_input):
                last_concert_name = get_last_upcoming_concert_name_from_history(history)
                if last_concert_name:
                    for index, concert in enumerate(search_results.results):
                        if concert.name.strip() == last_concert_name:
                            start_index = index + 1
                            break
                    logger.info(
                        "Upcoming concert continuation matched prior concert '%s' at index %s",
                        last_concert_name,
                        start_index - 1,
                    )

            upcoming_response = build_upcoming_concert_response(
                search_results,
                start_index=start_index,
            )
            response_payload = build_response_payload(
                response_html=upcoming_response["response"],
                suggested_prompts=upcoming_response["suggested_prompts"],
            )
            store_deterministic_turn(
                session_uuid=session_uuid,
                history=history,
                user_input=user_input,
                response_text=re.sub(r"<[^>]+>", "", upcoming_response["response"]).replace(
                    "&apos;", "'"
                ),
                suggested_prompts=upcoming_response["suggested_prompts"],
            )
            return response_payload
        except Exception as e:
            logger.warning(f"Upcoming concert cache search failed: {e}")
            search_results_provider = ConcertCacheSearchResultsProvider(
                "Search Failed", e
            )
    elif is_concert_cache_relevant_request(user_input):
        # Custom system prompt
        concert_info_system_prompt_generator = SystemPromptGenerator(
            background=[
                "This assistant is a knowledgeable AI designed to extract the names and dates of concerts from given input.",
                "It the input is provided by users visiting the website of Red Butte Garden & Arboretum, a botanical Garden in Salt Lake City, Utah.",
                "Red Butte Garden is a concert venue.",
            ],
            steps=[
                "Analyze the user's input to understand the context and intent.",
                "Extract the names of any concerts that were mentioned by the user.",
            ],
            output_instructions=[
                "Respond with only the name of the concert mentioned by the user",
            ],
        )

        concert_info_agent = AtomicAgent[BasicChatInputSchema, ConcertInfoOutputSchema](
            config=AgentConfig(
                client=client,
                model="gpt-5.4-nano-2026-03-17",
                system_prompt_generator=concert_info_system_prompt_generator,
                history=history,
                model_api_parameters={
                    "store": True,
                }
            )
        )

        concert_cache_search_input: Optional[ConcertCacheToolInputSchema] = None

        try:
            logger.info("Tool route: concert_name_extraction_agent")
            concert_info_agent_response = concert_info_agent.run(input_schema)
            logger.info(f"Concert Cache Info Agent Response: {concert_info_agent_response}")
            concert_name = concert_info_agent_response.concert_name.strip()
            if concert_name:
                concert_cache_search_input = ConcertCacheToolInputSchema(name=concert_name)
        except InstructorRetryException as e:
            logger.error("Concert Cache Info Agent Retry exception: %s", e)
        except Exception as e:
            logger.error(f"Concert cache info agent failed: {e}")

        if concert_cache_search_input:
            try:
                logger.info("Tool route: concert_cache_search")
                search_results = concert_cache_search_tool.run(concert_cache_search_input)
                logger.info(f"Concert cache search results: {search_results}")
                if is_concert_ticket_purchase_request(user_input):
                    ticket_response = build_concert_ticket_response(search_results)
                    return build_response_payload(
                        response_html=ticket_response["response"],
                        suggested_prompts=ticket_response["suggested_prompts"],
                    )
                if is_concert_timing_request(user_input):
                    timing_response = build_concert_timing_response(search_results)
                    return build_response_payload(
                        response_html=timing_response["response"],
                        suggested_prompts=timing_response["suggested_prompts"],
                    )
                search_results_provider = ConcertCacheSearchResultsProvider(
                    "Concert Info Search Results", search_results
                )
            except Exception as e:
                logger.warning(f"Concert cache search failed: {e}")
                search_results_provider = ConcertCacheSearchResultsProvider(
                    "Search Failed", e
                )

    if history.get_message_count() == 0:
        # Initialize history with an initial message from the assistant
        initial_message = CustomOutputSchema(
            chat_message="Hello! How can I assist you today?",
            suggested_user_prompts=[
                "What events are coming up at the Garden?",
                "What is blooming right now?",
            ],
        )
        history.add_message("assistant", initial_message)

    
    current_datetime = datetime.now().astimezone()
    current_datetime_string = format_context_datetime(current_datetime)
    concert_cache_refreshed_at = get_concert_cache_refreshed_at()

    background = [
        "You are a knowledgeable AI agent designed to be helpful, friendly, and informative.",
        "You provide assistance to users visiting the website of Red Butte Garden & Arboretum, a botanical garden in Salt Lake City, Utah.",
        "Red Butte Garden functions as a popular local concert venue and is a part of the University of Utah.",
        "Your role is to provide information about Red Butte Garden, including concerts, other Garden events, plant collections, bloom activity, and visitor-facing details found on the website.",
        f"""Red Butte Garden is open seven days a week unless otherwise noted. Garden hours change seasonally.

*On dates that concerts are scheduled, the Garden will close at 5pm.

    January-February 10am-5pm
    March 9am-5pm
    April 9am-7:30pm
    May-August 9am-9pm*
        Thursdays, May-Aug 7am-9pm*
    September 9am-7:30pm*
    October-December 9am-5pm

The Garden is closed on Thanksgiving Day and December 24-January 1.

The current date and time is {current_datetime_string}
""",
    ]

    if concert_cache_refreshed_at:
        background.append(
            f"The local concert cache was last refreshed at {format_context_datetime(concert_cache_refreshed_at)}."
        )
    else:
        background.append(
            "The local concert cache refresh time is unavailable."
        )

    # Custom system prompt
    system_prompt_generator = SystemPromptGenerator(
        background=background,
        steps=[
            "Analyze the user's input to understand the context and intent.",
            "Use any provided search-result context before relying on general knowledge.",
            "Concert Info Search Results contains the latest concert cache information.",
            "Garden Event Search Results contains non-concert event data from the Django site.",
            "Plants App Search Results contains structured data from the plants app, including taxonomy, species, collections, bloom events, garden areas, and images.",
            "Formulate a relevant and informative response based on the assistant's knowledge.",
            "Generate 3 suggested follow-up prompts for the user to explore the topic further.",
        ],
        output_instructions=[
            "Provide clear, concise, and accurate information in response to user queries.",
            "Prefer tool-backed facts when they are available in the provided context.",
            "If the provided context is empty or unavailable, say so instead of inventing details.",
            "Do not offer to perform additional tasks",
            "Maintain a friendly and professional tone throughout the conversation.",
            "Focus answers on topics relevant to visitors of Red Butte Garden & Arboretum, its concerts, its non-concert events, and its plant collection. Politely decline requests that are clearly unrelated.",
            "Conclude each response with 3 relevant suggested follow-up prompts. Phrase the prompts as if they were being asked by the user.",
        ],
        context_providers={
            "Latest concert information search results": search_results_provider,
            **(
                {"Garden event search results": garden_event_results_provider}
                if garden_event_results_provider
                else {}
            ),
            **(
                {"Plants app search results": plant_knowledge_results_provider}
                if plant_knowledge_results_provider
                else {}
            ),
            **(
                {"Concert cache refresh status": refresh_status_provider}
                if refresh_status_provider
                else {}
            ),
        },
    )

    # Agent setup with specified configuration and custom output schema
    agent = AtomicAgent[BasicChatInputSchema, CustomOutputSchema](
        config=AgentConfig(
            client=client,
            model="gpt-5.4-nano-2026-03-17",
            system_prompt_generator=system_prompt_generator,
            history=history,
            model_api_parameters={
                "store": True,
            }
        )
    )

    # Process the user's input through the agent
    try:
        response = agent.run(input_schema)
    except InstructorRetryException as e:
        logger.error("Retry exception: %s", e)
        return {
            "response": "Sorry, I'm having trouble processing your request. Please try again later.",
            "suggested_prompts": [],
            "messages": [
                {
                    "kind": "final",
                    "response": "Sorry, I'm having trouble processing your request. Please try again later.",
                }
            ],
        }

    # Display the agent's response
    logger.info(f"Agent: {response.chat_message}")

    # Display the suggested prompts
    for i, prompt in enumerate(response.suggested_user_prompts, 1):
        logger.info(f"{i}. {prompt}")

    response_text: str = response.chat_message

    save_user_history(session_uuid, history)

    response_html = render_response_html(response_text)

    logger.info(f'HTML conversion response: {response_html}')

    return build_response_payload(
        response_html=response_html,
        suggested_prompts=response.suggested_user_prompts,
    )
