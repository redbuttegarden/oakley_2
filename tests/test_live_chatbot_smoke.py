import importlib
import os
import socket
import unittest
from urllib.parse import urlparse
from uuid import uuid4
from unittest.mock import patch

from tests.helpers import FakeDynamoResource, clear_project_modules


def _looks_like_real_secret(value: str | None) -> bool:
    if not value:
        return False

    normalized_value = value.strip().lower()
    if not normalized_value:
        return False

    return not (
        normalized_value.startswith("test-")
        or "replace-with" in normalized_value
        or normalized_value == "your-openai-api-key"
    )


class LiveChatbotSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if os.environ.get("RUN_LIVE_CHATBOT_SMOKE_TESTS") != "1":
            raise unittest.SkipTest(
                "Set RUN_LIVE_CHATBOT_SMOKE_TESTS=1 to enable the live chatbot smoke tests."
            )

        openai_api_key = os.environ.get("OPENAI_API_KEY")
        data_api_base_url = os.environ.get("RED_BUTTE_DATA_API_BASE_URL")
        data_api_key = os.environ.get("RED_BUTTE_DATA_API_KEY") or os.environ.get(
            "CHATBOT_API_KEY"
        )

        if not (
            _looks_like_real_secret(openai_api_key)
            and data_api_base_url
            and _looks_like_real_secret(data_api_key)
        ):
            raise unittest.SkipTest(
                "Set RUN_LIVE_CHATBOT_SMOKE_TESTS=1 with real OPENAI_API_KEY, "
                "RED_BUTTE_DATA_API_BASE_URL, and RED_BUTTE_DATA_API_KEY "
                "(or CHATBOT_API_KEY) to enable the live chatbot smoke tests."
            )

        parsed_base_url = urlparse(data_api_base_url)
        data_api_host = parsed_base_url.hostname
        if not data_api_host:
            raise unittest.SkipTest(
                "RED_BUTTE_DATA_API_BASE_URL must include a valid hostname for live smoke tests."
            )

        try:
            socket.getaddrinfo(data_api_host, parsed_base_url.port)
        except socket.gaierror as exc:
            raise unittest.SkipTest(
                f"Skipping live chatbot smoke tests because {data_api_host!r} is not resolvable: {exc}"
            ) from exc

        clear_project_modules()
        cls.fake_dynamo = FakeDynamoResource()

        os.environ["CHATBOT_TEST_MODE"] = "false"

        with patch("boto3.resource", return_value=cls.fake_dynamo):
            cls.chatbot_agent = importlib.import_module("chatbot_agent")
            cls.red_butte_site_search = importlib.import_module("red_butte_site_search")

    def assert_live_chat_response_ok(self, response: dict) -> None:
        self.assertIsInstance(response, dict)
        self.assertTrue(response.get("response"))
        self.assertNotIn(
            "Sorry, I'm having trouble processing your request",
            response["response"],
        )
        self.assertIn("suggested_prompts", response)
        self.assertIsInstance(response["suggested_prompts"], list)
        self.assertGreaterEqual(len(response["suggested_prompts"]), 1)

    def submit_prompt(self, prompt: str) -> dict:
        print(f"\nSubmitting live chatbot prompt: {prompt}")
        return self.chatbot_agent.get_response(prompt, uuid4())

    def test_live_official_site_lookup_smoke(self) -> None:
        site_match = self.red_butte_site_search.find_best_site_match(
            "When is the RBG member pre-sale?"
        )

        self.assertIsNotNone(site_match)
        self.assertEqual(site_match["url"], "https://redbuttegarden.org/concerts/")
        self.assertGreater(len(site_match["top_matches"]), 0)

    def test_live_chatbot_handles_non_concert_events_prompt(self) -> None:
        response = self.submit_prompt(
            "What non-concert events are coming up at Red Butte Garden?"
        )

        self.assert_live_chat_response_ok(response)
        self.assertRegex(
            response["response"].lower(),
            r"(event|class|workshop|lecture|sale|garden)",
        )

    def test_live_chatbot_handles_species_prompt(self) -> None:
        response = self.submit_prompt("Tell me about Rosa woodsii.")

        self.assert_live_chat_response_ok(response)
        self.assertRegex(response["response"].lower(), r"(rosa woodsii|woods rose|rose)")

    def test_live_chatbot_handles_bloom_prompt(self) -> None:
        response = self.submit_prompt("What plants are blooming right now?")

        self.assert_live_chat_response_ok(response)
        self.assertRegex(response["response"].lower(), r"(bloom|flower|garden|plant)")


if __name__ == "__main__":
    unittest.main()
