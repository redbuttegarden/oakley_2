import os
from typing import Any, Optional

import requests
from pydantic import Field

from atomic_agents import BaseIOSchema, BaseTool, BaseToolConfig


class PlantKnowledgeSearchToolInputSchema(BaseIOSchema):
    """Input for searching Red Butte Garden plant data exposed by Django."""

    query: str = Field(
        default="",
        description="Search query for Red Butte Garden plant knowledge.",
    )
    in_bloom: bool = Field(
        default=False,
        description="Whether to restrict results to currently blooming content.",
    )


class PlantKnowledgeSearchToolOutputSchema(BaseIOSchema):
    """Structured plant search results returned from the Django plants integration."""

    query: str = Field(..., description="The search query used for the request.")
    in_bloom: bool = Field(
        ...,
        description="Whether the Django endpoint filtered to current bloom activity.",
    )
    families: list[dict[str, Any]] = Field(
        ...,
        description="Matching plant family records.",
    )
    genera: list[dict[str, Any]] = Field(
        ...,
        description="Matching plant genus records.",
    )
    species: list[dict[str, Any]] = Field(
        ...,
        description="Matching plant species records.",
    )
    collections: list[dict[str, Any]] = Field(
        ...,
        description="Matching living plant collection records.",
    )
    garden_areas: list[dict[str, Any]] = Field(
        ...,
        description="Matching garden area records.",
    )
    bloom_events: list[dict[str, Any]] = Field(
        ...,
        description="Matching bloom event records.",
    )
    species_images: list[dict[str, Any]] = Field(
        ...,
        description="Matching species image records.",
    )
    locations: list[dict[str, Any]] = Field(
        ...,
        description="Matching location records.",
    )
    counts: dict[str, int] = Field(
        ...,
        description="Per-section counts returned by the Django endpoint.",
    )


class PlantKnowledgeSearchToolConfig(BaseToolConfig):
    max_results: int = 5
    timeout_seconds: float = 10.0
    base_url: str = ""
    api_key: str = ""


class PlantKnowledgeSearchTool(
    BaseTool[PlantKnowledgeSearchToolInputSchema, PlantKnowledgeSearchToolOutputSchema]
):
    def __init__(
        self,
        config: PlantKnowledgeSearchToolConfig = PlantKnowledgeSearchToolConfig(),
    ):
        super().__init__(config)
        self.max_results = config.max_results
        self.timeout_seconds = config.timeout_seconds
        self.base_url = (
            config.base_url or os.getenv("RED_BUTTE_DATA_API_BASE_URL", "")
        ).rstrip("/")
        self.api_key = (
            config.api_key
            or os.getenv("RED_BUTTE_DATA_API_KEY")
            or os.getenv("OAKLEY_CHAT_API_KEY")
            or os.getenv("CHATBOT_API_KEY", "")
        )

    def run(
        self,
        params: PlantKnowledgeSearchToolInputSchema,
        max_results: Optional[int] = None,
    ) -> PlantKnowledgeSearchToolOutputSchema:
        if not self.base_url or not self.api_key:
            raise ValueError("Red Butte data API is not configured")

        response = requests.get(
            f"{self.base_url}/plants/",
            params={
                "q": params.query,
                "limit": max_results or self.max_results,
                "in_bloom": "true" if params.in_bloom else "false",
            },
            headers={
                "x-api-key": self.api_key,
                "Accept": "application/json",
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return PlantKnowledgeSearchToolOutputSchema(**response.json())
