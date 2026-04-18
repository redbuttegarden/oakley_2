import io
import json
from datetime import datetime
import unittest
from unittest.mock import patch

import pytz

from tests.helpers import load_project_modules


modules = load_project_modules("tools.get_concert_events_from_cache")
concert_tool_module = modules["tools.get_concert_events_from_cache"]


SAMPLE_CONCERTS = [
    {
        "name": "Indigo Girls",
        "startTime": "2025-08-20T01:30:00Z",
        "doorsOpenTime": "2025-08-20T00:30:00Z",
        "status": "notOnSale",
        "statusMsg": "On Sale",
        "onSaleTime": "2025-08-01T16:00:00Z",
        "preSaleStartTime": "2025-07-30T16:00:00Z",
        "performers": [
            {
                "name": "Indigo Girls",
                "role": "Headliner",
                "website": "https://example.com/indigo-girls",
                "socialLinks": [{"type": "facebook", "url": "https://example.com"}],
                "bio": "Ignored in results",
            }
        ],
        "subcategory": "Folk",
        "purchaseURL": "https://tickets.example.com/indigo-girls",
    },
    {
        "name": "The National Parks",
        "startTime": "2025-08-18T01:30:00Z",
        "doorsOpenTime": "2025-08-18T00:30:00Z",
        "statusMsg": "Sold Out",
        "performers": [
            {
                "name": "The National Parks",
                "role": "Headliner",
                "website": "https://example.com/the-national-parks",
                "socialLinks": [],
            }
        ],
        "subcategory": "Indie",
        "purchaseURL": "https://tickets.example.com/the-national-parks",
    },
]


class ConcertCacheSearchToolTests(unittest.TestCase):
    def test_run_returns_best_fuzzy_matches(self) -> None:
        tool = concert_tool_module.ConcertCacheSearchTool(
            config=concert_tool_module.ConcertCacheSearchToolConfig(max_results=1)
        )
        search_input = concert_tool_module.ConcertCacheToolInputSchema(
            name="indigo"
        )

        with patch.object(concert_tool_module, "load_concert_cache", return_value=SAMPLE_CONCERTS):
            result = tool.run(search_input)

        self.assertEqual(len(result.results), 1)
        self.assertEqual(result.results[0].name, "Indigo Girls")
        self.assertEqual(result.results[0].status, "On Sale")
        self.assertEqual(result.results[0].performers[0]["name"], "Indigo Girls")
        self.assertNotIn("bio", result.results[0].performers[0])
        self.assertFalse(result.results[0].is_sold_out)
        self.assertEqual(result.results[0].status_code, "notOnSale")
        self.assertEqual(
            result.results[0].on_sale_time.isoformat(),
            "2025-08-01T10:00:00-06:00",
        )
        self.assertEqual(
            result.results[0].pre_sale_start_time.isoformat(),
            "2025-07-30T10:00:00-06:00",
        )

    def test_get_upcoming_concerts_returns_soonest_concert_first(self) -> None:
        with patch.object(concert_tool_module, "load_concert_cache", return_value=SAMPLE_CONCERTS):
            result = concert_tool_module.get_upcoming_concerts(
                max_results=2,
                now=datetime(2025, 8, 17, tzinfo=pytz.UTC),
            )

        self.assertEqual(len(result.results), 2)
        self.assertEqual(result.results[0].name, "The National Parks")
        self.assertEqual(result.results[1].name, "Indigo Girls")
        self.assertTrue(result.results[0].is_sold_out)

    def test_exact_lookup_matches_every_concert_in_live_cache(self) -> None:
        tool = concert_tool_module.ConcertCacheSearchTool(
            config=concert_tool_module.ConcertCacheSearchToolConfig(max_results=1)
        )
        live_concerts = concert_tool_module.load_concert_cache()

        for concert in live_concerts:
            with self.subTest(concert=concert["name"]):
                search_input = concert_tool_module.ConcertCacheToolInputSchema(
                    name=concert["name"]
                )
                result = tool.run(search_input)

                self.assertGreaterEqual(len(result.results), 1)
                self.assertEqual(result.results[0].name, concert["name"])

    def test_load_concert_cache_payload_supports_new_cache_shape(self) -> None:
        cache_payload = {
            "refreshedAt": "2026-04-18T12:00:00Z",
            "events": SAMPLE_CONCERTS,
        }

        with patch("builtins.open", return_value=io.StringIO(json.dumps(cache_payload))):
            payload = concert_tool_module.load_concert_cache_payload()

        self.assertEqual(payload["refreshedAt"], "2026-04-18T12:00:00Z")
        self.assertEqual(len(payload["events"]), 2)

    def test_load_concert_cache_payload_supports_legacy_list_shape(self) -> None:
        with patch("builtins.open", return_value=io.StringIO(json.dumps(SAMPLE_CONCERTS))):
            payload = concert_tool_module.load_concert_cache_payload()

        self.assertIsNone(payload["refreshedAt"])
        self.assertEqual(len(payload["events"]), 2)

    def test_get_concert_cache_refreshed_at_parses_timestamp(self) -> None:
        cache_payload = {
            "refreshedAt": "2026-04-18T12:00:00Z",
            "events": SAMPLE_CONCERTS,
        }

        with patch("builtins.open", return_value=io.StringIO(json.dumps(cache_payload))):
            refreshed_at = concert_tool_module.get_concert_cache_refreshed_at()

        self.assertEqual(refreshed_at.isoformat(), "2026-04-18T12:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
