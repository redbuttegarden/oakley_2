import os
from typing import Any, Optional

import requests
from pydantic import Field

from atomic_agents import BaseIOSchema, BaseTool, BaseToolConfig


class GardenEventSearchToolInputSchema(BaseIOSchema):
    """Input for searching normalized non-concert Red Butte Garden event data."""

    query: str = Field(
        default="",
        description="Search query for non-concert Red Butte Garden events.",
    )


class GardenEventSearchToolOutputSchema(BaseIOSchema):
    """Normalized non-concert Garden event results returned from Django."""

    query: str = Field(..., description="The search query used for the request.")
    upcoming_only: bool = Field(
        ...,
        description="Whether the Django endpoint was asked to focus on upcoming events.",
    )
    count: int = Field(..., description="Number of normalized event results returned.")
    results: list[dict[str, Any]] = Field(
        ...,
        description="Normalized Red Butte Garden non-concert event results.",
    )


class GardenEventSearchToolConfig(BaseToolConfig):
    max_results: int = 5
    timeout_seconds: float = 10.0
    base_url: str = ""
    api_key: str = ""


class GardenEventSearchTool(
    BaseTool[GardenEventSearchToolInputSchema, GardenEventSearchToolOutputSchema]
):
    def __init__(
        self, config: GardenEventSearchToolConfig = GardenEventSearchToolConfig()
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
        params: GardenEventSearchToolInputSchema,
        max_results: Optional[int] = None,
    ) -> GardenEventSearchToolOutputSchema:
        if not self.base_url or not self.api_key:
            raise ValueError("Red Butte data API is not configured")

        response = requests.get(
            f"{self.base_url}/events/",
            params={
                "q": params.query,
                "limit": max_results or self.max_results,
                "upcoming_only": "true",
            },
            headers={
                "x-api-key": self.api_key,
                "Accept": "application/json",
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return GardenEventSearchToolOutputSchema(**response.json())
