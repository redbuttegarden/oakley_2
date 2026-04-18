import json
import pytz
from datetime import datetime
from typing import Any, List, Optional

from rapidfuzz import fuzz, process
from pydantic import Field

from atomic_agents import BaseIOSchema, BaseTool, BaseToolConfig

from logging_config import setup_logger

logger = setup_logger(__name__)
CONCERT_CACHE_PATH = "cache/concert_cache.json"


################
# INPUT SCHEMA #
################
class ConcertCacheToolInputSchema(BaseIOSchema):
    """
    Schema for input to a tool for getting Red Butte Garden Concert events.
    Returns a list of concert events
    """

    name: str = Field(..., description="Name of concert event.")


####################
# OUTPUT SCHEMA(S) #
####################
class ConcertCacheSearchResultItemSchema(BaseIOSchema):
    """This schema represents a single concert event result item"""

    name: str = Field(..., description="The name of the event")
    start_time: datetime = Field(..., description="The start time of the event")
    doors_open_time: datetime = Field(..., description="The date and time when doors open for the event")
    status: str = Field(..., description="The current status of the event; e.g. Sold out or in pre-sale")
    performers: list[dict[str, Any]] = Field(..., description="List of performers and their related info associated with the event")
    genre: str = Field(..., description="Genre/subcategory of the event")
    purchaseURL: str = Field(..., description="Link to ticket vendor for event purchase")
    is_sold_out: bool = Field(..., description="Whether the concert is currently sold out")
    status_code: str = Field(..., description="Machine-readable event status")
    on_sale_time: Optional[datetime] = Field(
        default=None,
        description="When tickets go on sale, if known",
    )
    pre_sale_start_time: Optional[datetime] = Field(
        default=None,
        description="When presale starts, if known",
    )


class ConcertCacheSearchToolOutputSchema(BaseIOSchema):
    """This schema represents the output of the concert cache search tool."""

    results: List[ConcertCacheSearchResultItemSchema] = Field(..., description="List of concert search result items")


##############
# TOOL LOGIC #
##############
class ConcertCacheSearchToolConfig(BaseToolConfig):
    max_results: int = 10


class ConcertCacheSearchTool(BaseTool[ConcertCacheToolInputSchema, ConcertCacheSearchToolOutputSchema]):
    """
    Tool for performing searches on the cache of Concert events.

    Attributes:
        input_schema (ConcertCacheToolInputSchema): The schema for the input data.
        output_schema (ConcertCacheSearchToolOutputSchema): The schema for the output data.
        max_results (int): The maximum number of search results to return.
    """

    def __init__(self, config: ConcertCacheSearchToolConfig = ConcertCacheSearchToolConfig()):
        """
        Initializes the ConcertCacheSearchTool.

        Args:
            config (ConcertCacheSearchToolConfig):
                Configuration for the tool such as max results.
        """
        super().__init__(config)
        self.max_results = config.max_results

    def run(self, params: ConcertCacheToolInputSchema, max_results: Optional[int] = None) -> ConcertCacheSearchToolOutputSchema:
        """
        Runs the ConcertCacheSearchTool with the given parameters.

        Args:
            params (ConcertCacheToolInputSchema): The input parameters for the tool, adhering to the input schema.
            max_results (Optional[int]): The maximum number of search results to return.

        Returns:
            ConcertCacheSearchToolOutputSchema: The output of the tool, adhering to the output schema.

        Raises:
            Exception: If the search fails.
        """
        concerts = load_concert_cache()

        # Extract concert names
        concert_names = [concert['name'] for concert in concerts]

        # Define your search parameters
        search_string = params.name

        # Use rapidfuzz to find the best matches
        matches = process.extract(search_string, concert_names, scorer=fuzz.partial_ratio, limit=10)
        
        # Create a mapping of name to score
        score_map = {match[0]: match[1] for match in matches}

        logger.info(f'Concert match score map: {score_map}')

        # Filter concerts by name and optionally date
        matched_concerts = []
        for concert in concerts:
            name = concert.get('name')

            if name in score_map:
                concert['score'] = score_map[name]
                concert = normalize_concert(concert)
                matched_concerts.append(concert)

        # Sort by score descending
        sorted_results = sorted(matched_concerts, key=lambda x: x.get("score", 0), reverse=True)

        filtered_results = sorted_results[: max_results or self.max_results]

        return ConcertCacheSearchToolOutputSchema(
            results=[
                ConcertCacheSearchResultItemSchema(
                    name=result["name"], 
                    start_time=result["startTime"],
                    doors_open_time=result["doorsOpenTime"],
                    status=result["statusMsg"],
                    performers=result['performers'],
                genre=result['subcategory'],
                purchaseURL=result['purchaseURL'],
                is_sold_out=result.get("isSoldOut", False),
                status_code=result.get("status", ""),
                on_sale_time=result.get("onSaleTime"),
                pre_sale_start_time=result.get("preSaleStartTime"),
            )
            for result in filtered_results
        ],
    )


def load_concert_cache(cache_path: str = CONCERT_CACHE_PATH) -> list[dict[str, Any]]:
    payload = load_concert_cache_payload(cache_path)
    return payload["events"]


def load_concert_cache_payload(cache_path: str = CONCERT_CACHE_PATH) -> dict[str, Any]:
    with open(cache_path, "r") as file:
        payload = json.load(file)

    if isinstance(payload, list):
        return {"refreshedAt": None, "events": payload}

    return {
        "refreshedAt": payload.get("refreshedAt"),
        "events": payload.get("events", []),
    }


def get_concert_cache_refreshed_at(cache_path: str = CONCERT_CACHE_PATH) -> Optional[datetime]:
    refreshed_at = load_concert_cache_payload(cache_path).get("refreshedAt")
    if not refreshed_at:
        return None

    return datetime.fromisoformat(refreshed_at.replace("Z", "+00:00"))


def normalize_concert(concert: dict[str, Any]) -> dict[str, Any]:
    normalized_concert = dict(concert)
    mountain_tz = pytz.timezone("America/Denver")

    def parse_timestamp(value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None

        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=pytz.UTC
        )

    start_time = parse_timestamp(normalized_concert["startTime"])
    doors_open_time = parse_timestamp(normalized_concert["doorsOpenTime"])

    normalized_concert["startTime"] = start_time.astimezone(mountain_tz)
    normalized_concert["doorsOpenTime"] = doors_open_time.astimezone(mountain_tz)
    for key in ("onSaleTime", "preSaleStartTime"):
        timestamp = parse_timestamp(normalized_concert.get(key))
        normalized_concert[key] = (
            timestamp.astimezone(mountain_tz) if timestamp is not None else None
        )

    keys_to_keep = ["name", "role", "website", "socialLinks"]
    normalized_concert["performers"] = [
        {key: performer[key] for key in keys_to_keep if key in performer}
        for performer in normalized_concert["performers"]
    ]
    normalized_concert["isSoldOut"] = normalized_concert.get("isSoldOut", False) or (
        normalized_concert.get("status") == "soldOut"
        or str(normalized_concert.get("statusMsg", "")).strip().lower() == "sold out"
    )
    return normalized_concert


def get_upcoming_concerts(
    max_results: int = 5,
    now: Optional[datetime] = None,
    cache_path: str = CONCERT_CACHE_PATH,
) -> ConcertCacheSearchToolOutputSchema:
    concerts = load_concert_cache(cache_path)
    current_time = now or datetime.now(pytz.UTC)

    upcoming_concerts = []
    for concert in concerts:
        normalized_concert = normalize_concert(concert)
        if normalized_concert["startTime"].astimezone(pytz.UTC) >= current_time.astimezone(
            pytz.UTC
        ):
            upcoming_concerts.append(normalized_concert)

    sorted_results = sorted(upcoming_concerts, key=lambda concert: concert["startTime"])
    filtered_results = sorted_results[:max_results]

    return ConcertCacheSearchToolOutputSchema(
        results=[
            ConcertCacheSearchResultItemSchema(
                name=result["name"],
                start_time=result["startTime"],
                doors_open_time=result["doorsOpenTime"],
                status=result["statusMsg"],
                performers=result["performers"],
                genre=result["subcategory"],
                purchaseURL=result["purchaseURL"],
                is_sold_out=result.get("isSoldOut", False),
                status_code=result.get("status", ""),
                on_sale_time=result.get("onSaleTime"),
                pre_sale_start_time=result.get("preSaleStartTime"),
            )
            for result in filtered_results
        ]
    )


#################
# EXAMPLE USAGE #
#################
if __name__ == "__main__":
    from rich.console import Console
    from dotenv import load_dotenv

    load_dotenv()
    rich_console = Console()

    search_tool_instance = ConcertCacheSearchTool(
        config=ConcertCacheSearchToolConfig(max_results=5)
    )

    search_input = ConcertCacheToolInputSchema(
        name="Keb' Mo'",
    )

    output = search_tool_instance.run(search_input)

    rich_console.print(output)
