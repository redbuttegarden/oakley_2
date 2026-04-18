import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests.helpers import load_project_modules


modules = load_project_modules("generate_concert_event_cache", "generate_faq_cache")
concert_cache_script = modules["generate_concert_event_cache"]
faq_cache_script = modules["generate_faq_cache"]


class FakeResponse:
    def __init__(self, payload, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        if isinstance(payload, (bytes, bytearray)):
            self.content = payload
        else:
            self.content = json.dumps(payload).encode("utf-8")

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class CacheGenerationTests(unittest.TestCase):
    def test_extract_faqs_from_html(self) -> None:
        html = """
        <div class="accordion-item">
          <button class="accordion-button">Can I bring a chair?</button>
          <div class="accordion-body">Yes, low-profile chairs are allowed.</div>
        </div>
        <div class="accordion-item">
          <button class="accordion-button">Can I bring outside food?</button>
          <div class="accordion-body">Outside food is not permitted.</div>
        </div>
        """

        faqs = faq_cache_script.extract_faqs_from_html(html)

        self.assertEqual(len(faqs), 2)
        self.assertEqual(faqs[0]["question"], "Can I bring a chair?")
        self.assertEqual(faqs[1]["answer"], "Outside food is not permitted.")

    def test_build_faq_cache_adds_embeddings(self) -> None:
        faq_cache = faq_cache_script.build_faq_cache(
            [{"question": "Q1", "answer": "A1"}],
            embedding_fn=lambda text: [0.1, 0.2, len(text)],
        )

        self.assertEqual(faq_cache[0]["embedding"], [0.1, 0.2, len("Q1 A1")])

    def test_generate_faq_cache_writes_output_file(self) -> None:
        html = """
        <div class="accordion-item">
          <button class="accordion-button">Do members get presale access?</button>
          <div class="accordion-body">Yes, members receive presale access.</div>
        </div>
        """

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "faq_cache.json"
            faq_cache = faq_cache_script.generate_faq_cache(
                url="https://example.com/faq",
                output_path=str(output_path),
                request_get=lambda url: FakeResponse(html.encode("utf-8")),
                embedding_fn=lambda text: [1.0, 2.0, 3.0],
            )

            saved_payload = json.loads(output_path.read_text())

        self.assertEqual(faq_cache[0]["embedding"], [1.0, 2.0, 3.0])
        self.assertEqual(saved_payload[0]["question"], "Do members get presale access?")

    def test_refresh_concert_cache_writes_output_file(self) -> None:
        concert_payload = [
            {"name": "Lake Street Dive", "status": "soldOut", "statusMsg": "Sold Out"}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "concert_cache.json"
            saved_payload = concert_cache_script.refresh_concert_cache(
                url="https://example.com/flow",
                output_path=str(output_path),
                request_post=lambda url: FakeResponse(concert_payload),
            )
            persisted_payload = json.loads(output_path.read_text())

        self.assertIn("refreshedAt", saved_payload)
        self.assertEqual(saved_payload, persisted_payload)
        self.assertEqual(saved_payload["events"][0]["name"], "Lake Street Dive")
        self.assertTrue(saved_payload["events"][0]["isSoldOut"])

    def test_build_concert_cache_payload_adds_refresh_time_and_sold_out_flag(self) -> None:
        payload = concert_cache_script.build_concert_cache_payload(
            [
                {"name": "Show A", "status": "soldOut", "statusMsg": "Sold Out"},
                {"name": "Show B", "status": "notOnSale", "statusMsg": "Ticket Info"},
            ],
            refreshed_at="2026-04-18T12:00:00Z",
        )

        self.assertEqual(payload["refreshedAt"], "2026-04-18T12:00:00Z")
        self.assertTrue(payload["events"][0]["isSoldOut"])
        self.assertFalse(payload["events"][1]["isSoldOut"])

    def test_build_cache_timestamp_is_utc_isoformat(self) -> None:
        timestamp = concert_cache_script.build_cache_timestamp(
            datetime(2026, 4, 18, 12, 34, 56, tzinfo=timezone.utc)
        )

        self.assertEqual(timestamp, "2026-04-18T12:34:56Z")


if __name__ == "__main__":
    unittest.main()
