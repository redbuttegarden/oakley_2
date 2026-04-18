import json
import os
import tempfile
import unittest
from pathlib import Path

from generate_concert_event_cache import refresh_concert_cache


FLOW_URL = os.environ.get("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL")
SKIP_LIVE_TEST = os.environ.get("SKIP_LIVE_CONCERT_REFRESH_TEST") == "1"


@unittest.skipUnless(
    FLOW_URL and not SKIP_LIVE_TEST,
    "Set POWER_AUTOMATE_CONCERT_DATA_FLOW_URL to enable the live concert refresh test, or SKIP_LIVE_CONCERT_REFRESH_TEST=1 to skip it.",
)
class LiveConcertRefreshTests(unittest.TestCase):
    def test_live_concert_refresh_endpoint_returns_valid_payload(self) -> None:
        self.assertTrue(
            FLOW_URL,
            "POWER_AUTOMATE_CONCERT_DATA_FLOW_URL must be set for the live concert refresh test.",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "concert_cache.json"
            payload = refresh_concert_cache(
                url=FLOW_URL,
                output_path=str(output_path),
            )
            persisted_payload = json.loads(output_path.read_text())

        self.assertEqual(payload, persisted_payload)
        self.assertIsInstance(payload, dict)
        self.assertIn("refreshedAt", payload)
        self.assertIn("events", payload)
        self.assertIsInstance(payload["events"], list)
        self.assertGreater(len(payload["events"]), 0)

        first_event = payload["events"][0]
        self.assertIn("name", first_event)
        self.assertIn("status", first_event)
        self.assertIn("statusMsg", first_event)
        self.assertIn("isSoldOut", first_event)


if __name__ == "__main__":
    unittest.main()
