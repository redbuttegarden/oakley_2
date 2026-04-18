import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from tests.helpers import load_project_modules


modules = load_project_modules("tools.refresh_concert_cache")
refresh_tool_module = modules["tools.refresh_concert_cache"]


class RefreshConcertCacheToolTests(unittest.TestCase):
    def test_is_concert_cache_stale_returns_true_without_timestamp(self) -> None:
        self.assertTrue(refresh_tool_module.is_concert_cache_stale(None))

    def test_tool_skips_refresh_when_cache_is_fresh(self) -> None:
        fresh_time = datetime.now(timezone.utc)
        tool = refresh_tool_module.RefreshConcertCacheTool(
            config=refresh_tool_module.RefreshConcertCacheToolConfig(max_age_hours=6)
        )

        with patch.object(
            refresh_tool_module,
            "get_concert_cache_refreshed_at",
            return_value=fresh_time,
        ), patch.object(refresh_tool_module, "refresh_concert_cache") as refresh_mock:
            result = tool.run(
                refresh_tool_module.RefreshConcertCacheToolInputSchema(
                    reason="When is the next concert?"
                )
            )

        self.assertFalse(result.refresh_attempted)
        self.assertFalse(result.refreshed)
        self.assertFalse(result.cache_was_stale)
        refresh_mock.assert_not_called()

    def test_tool_refreshes_stale_cache(self) -> None:
        stale_time = datetime.now(timezone.utc) - timedelta(hours=12)
        tool = refresh_tool_module.RefreshConcertCacheTool(
            config=refresh_tool_module.RefreshConcertCacheToolConfig(max_age_hours=6)
        )

        with patch.object(
            refresh_tool_module,
            "get_concert_cache_refreshed_at",
            return_value=stale_time,
        ), patch.object(
            refresh_tool_module,
            "refresh_concert_cache",
            return_value={"refreshedAt": "2026-04-18T15:00:00Z", "events": []},
        ) as refresh_mock:
            result = tool.run(
                refresh_tool_module.RefreshConcertCacheToolInputSchema(
                    reason="Are any concerts sold out?"
                )
            )

        self.assertTrue(result.refresh_attempted)
        self.assertTrue(result.refreshed)
        self.assertTrue(result.cache_was_stale)
        self.assertEqual(result.refreshed_at.isoformat(), "2026-04-18T15:00:00+00:00")
        refresh_mock.assert_called_once()

    def test_tool_handles_refresh_failure(self) -> None:
        stale_time = datetime.now(timezone.utc) - timedelta(hours=12)
        tool = refresh_tool_module.RefreshConcertCacheTool(
            config=refresh_tool_module.RefreshConcertCacheToolConfig(max_age_hours=6)
        )

        with patch.object(
            refresh_tool_module,
            "get_concert_cache_refreshed_at",
            return_value=stale_time,
        ), patch.object(
            refresh_tool_module,
            "refresh_concert_cache",
            side_effect=RuntimeError("401 Unauthorized"),
        ):
            result = tool.run(
                refresh_tool_module.RefreshConcertCacheToolInputSchema(
                    reason="Tell me about concert tickets"
                )
            )

        self.assertTrue(result.refresh_attempted)
        self.assertFalse(result.refreshed)
        self.assertTrue(result.cache_was_stale)
        self.assertIn("401 Unauthorized", result.message)


if __name__ == "__main__":
    unittest.main()
