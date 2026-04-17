import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tests.helpers import load_project_modules


modules = load_project_modules("tools.get_concert_events_from_cache")
concert_tool_module = modules["tools.get_concert_events_from_cache"]


SAMPLE_CONCERTS = [
    {
        "name": "Indigo Girls",
        "startTime": "2025-08-20T01:30:00Z",
        "doorsOpenTime": "2025-08-20T00:30:00Z",
        "statusMsg": "On Sale",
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
        real_open = open

        def fake_open(file, mode="r", *args, **kwargs):
            if Path(file).as_posix() == "cache/concert_cache.json":
                return io.StringIO(json.dumps(SAMPLE_CONCERTS))
            return real_open(file, mode, *args, **kwargs)

        with patch(
            "builtins.open",
            side_effect=fake_open,
        ):
            result = tool.run(search_input)

        self.assertEqual(len(result.results), 1)
        self.assertEqual(result.results[0].name, "Indigo Girls")
        self.assertEqual(result.results[0].status, "On Sale")
        self.assertEqual(result.results[0].performers[0]["name"], "Indigo Girls")
        self.assertNotIn("bio", result.results[0].performers[0])


if __name__ == "__main__":
    unittest.main()
