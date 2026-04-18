import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from atomic_agents import BaseIOSchema, BaseTool, BaseToolConfig
from pydantic import Field

from generate_concert_event_cache import refresh_concert_cache
from logging_config import setup_logger
from tools.get_concert_events_from_cache import get_concert_cache_refreshed_at

logger = setup_logger(__name__)


DEFAULT_MAX_CACHE_AGE_HOURS = 6.0


class RefreshConcertCacheToolInputSchema(BaseIOSchema):
    """Input schema for refreshing the concert cache when it is too stale."""

    reason: str = Field(..., description="Why the cache refresh is being considered.")
    force: bool = Field(
        default=False,
        description="Whether to refresh the cache even if it is not stale.",
    )


class RefreshConcertCacheToolOutputSchema(BaseIOSchema):
    """Output schema describing whether the concert cache was refreshed."""

    refresh_attempted: bool = Field(..., description="Whether a refresh was attempted.")
    refreshed: bool = Field(..., description="Whether the cache was refreshed successfully.")
    cache_was_stale: bool = Field(..., description="Whether the cache was stale before the tool ran.")
    refreshed_at: Optional[datetime] = Field(
        default=None,
        description="The cache refresh timestamp after the tool completed.",
    )
    message: str = Field(..., description="Summary of what the tool did.")


class RefreshConcertCacheToolConfig(BaseToolConfig):
    max_age_hours: float = DEFAULT_MAX_CACHE_AGE_HOURS


def get_concert_cache_max_age_hours(default: float = DEFAULT_MAX_CACHE_AGE_HOURS) -> float:
    raw_value = os.environ.get("CONCERT_CACHE_MAX_AGE_HOURS")
    if not raw_value:
        return default

    try:
        return float(raw_value)
    except ValueError:
        logger.warning(
            "Invalid CONCERT_CACHE_MAX_AGE_HOURS=%s. Falling back to %s hours.",
            raw_value,
            default,
        )
        return default


def is_concert_cache_stale(
    refreshed_at: Optional[datetime],
    now: Optional[datetime] = None,
    max_age_hours: float = DEFAULT_MAX_CACHE_AGE_HOURS,
) -> bool:
    if refreshed_at is None:
        return True

    current_time = now or datetime.now(timezone.utc)
    refreshed_time = refreshed_at.astimezone(timezone.utc)
    allowed_age = timedelta(hours=max_age_hours)
    return current_time.astimezone(timezone.utc) - refreshed_time > allowed_age


class RefreshConcertCacheTool(
    BaseTool[RefreshConcertCacheToolInputSchema, RefreshConcertCacheToolOutputSchema]
):
    """Tool for refreshing the local concert cache when it has gone stale."""

    def __init__(
        self,
        config: RefreshConcertCacheToolConfig = RefreshConcertCacheToolConfig(),
    ):
        super().__init__(config)
        self.max_age_hours = get_concert_cache_max_age_hours(config.max_age_hours)

    def run(
        self,
        params: RefreshConcertCacheToolInputSchema,
    ) -> RefreshConcertCacheToolOutputSchema:
        refreshed_at = get_concert_cache_refreshed_at()
        cache_is_stale = params.force or is_concert_cache_stale(
            refreshed_at, max_age_hours=self.max_age_hours
        )

        if not cache_is_stale:
            return RefreshConcertCacheToolOutputSchema(
                refresh_attempted=False,
                refreshed=False,
                cache_was_stale=False,
                refreshed_at=refreshed_at,
                message=(
                    f"Concert cache is still fresh enough for this request: {params.reason}"
                ),
            )

        try:
            payload = refresh_concert_cache()
            refreshed_timestamp = payload.get("refreshedAt")
            resolved_refreshed_at = (
                datetime.fromisoformat(refreshed_timestamp.replace("Z", "+00:00"))
                if refreshed_timestamp
                else get_concert_cache_refreshed_at()
            )
            return RefreshConcertCacheToolOutputSchema(
                refresh_attempted=True,
                refreshed=True,
                cache_was_stale=True,
                refreshed_at=resolved_refreshed_at,
                message=f"Concert cache refreshed successfully for: {params.reason}",
            )
        except Exception as exc:
            logger.warning("Concert cache refresh failed: %s", exc)
            return RefreshConcertCacheToolOutputSchema(
                refresh_attempted=True,
                refreshed=False,
                cache_was_stale=True,
                refreshed_at=refreshed_at,
                message=f"Concert cache refresh failed: {exc}",
            )
