import unittest
from unittest.mock import patch
from datetime import datetime
from html import escape
from types import SimpleNamespace

import pytz

from tests.helpers import load_project_modules


modules = load_project_modules(
    "chatbot_agent",
    "tools.get_concert_events_from_cache",
    stub_html_format_agent=True,
)
chatbot_agent = modules["chatbot_agent"]
concert_tool_module = modules["tools.get_concert_events_from_cache"]


class ChatbotAgentMatchingTests(unittest.TestCase):
    def test_is_concert_cache_relevant_request_detects_ticket_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_cache_relevant_request("Are any concerts sold out?")
        )

    def test_maybe_refresh_concert_cache_skips_non_concert_request(self) -> None:
        self.assertIsNone(
            chatbot_agent.maybe_refresh_concert_cache("How should I prune my roses?")
        )

    def test_maybe_refresh_concert_cache_invokes_tool_for_concert_request(self) -> None:
        fake_result = SimpleNamespace(refreshed=True)

        class FakeTool:
            def __init__(self) -> None:
                self.calls = []

            def run(self, params):
                self.calls.append(params)
                return fake_result

        tool = FakeTool()

        result = chatbot_agent.maybe_refresh_concert_cache(
            "What concerts are coming up?",
            refresh_tool=tool,
        )

        self.assertIs(result, fake_result)
        self.assertEqual(len(tool.calls), 1)
        self.assertEqual(tool.calls[0].reason, "What concerts are coming up?")

    def test_format_context_datetime_includes_timezone(self) -> None:
        denver = pytz.timezone("America/Denver")
        formatted = chatbot_agent.format_context_datetime(
            denver.localize(datetime(2026, 4, 18, 9, 30))
        )

        self.assertIn("2026-04-18", formatted)
        self.assertIn("9:30 AM", formatted)

    def test_build_concert_timing_response_uses_every_cached_concert(self) -> None:
        for concert in concert_tool_module.load_concert_cache():
            normalized_concert = concert_tool_module.normalize_concert(concert)
            search_results = SimpleNamespace(
                results=[
                    SimpleNamespace(
                        name=normalized_concert["name"],
                        start_time=normalized_concert["startTime"],
                        doors_open_time=normalized_concert["doorsOpenTime"],
                    )
                ]
            )

            with self.subTest(concert=concert["name"]):
                response = chatbot_agent.build_concert_timing_response(search_results)
                expected_date = chatbot_agent.format_concert_date(
                    normalized_concert["startTime"]
                )
                expected_doors_time = chatbot_agent.format_concert_time(
                    normalized_concert["doorsOpenTime"]
                )
                expected_start_time = chatbot_agent.format_concert_time(
                    normalized_concert["startTime"]
                )

                self.assertIn(escape(concert["name"]), response["response"])
                self.assertIn(expected_date, response["response"])
                self.assertIn(expected_doors_time, response["response"])
                self.assertIn(expected_start_time, response["response"])

    def test_build_upcoming_concert_response_uses_first_result(self) -> None:
        denver = pytz.timezone("America/Denver")
        search_results = SimpleNamespace(
            results=[
                SimpleNamespace(
                    name="Big Head Todd and The Monsters with Theoretical Blonde",
                    start_time=denver.localize(datetime(2026, 5, 31, 19, 0)),
                    doors_open_time=denver.localize(datetime(2026, 5, 31, 18, 0)),
                ),
                SimpleNamespace(
                    name="An Acoustic Evening with Trey Anastasio",
                    start_time=denver.localize(datetime(2026, 6, 2, 19, 0)),
                    doors_open_time=denver.localize(datetime(2026, 6, 2, 18, 0)),
                ),
            ]
        )

        response = chatbot_agent.build_upcoming_concert_response(search_results)

        self.assertIn("Big Head Todd and The Monsters", response["response"])
        self.assertNotIn("Trey Anastasio", response["response"])

    def test_is_upcoming_concert_request_detects_next_concert_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_upcoming_concert_request("When is the next concert at Red Butte Garden?")
        )

    def test_is_upcoming_concert_request_ignores_specific_artist_question(self) -> None:
        self.assertFalse(
            chatbot_agent.is_upcoming_concert_request("When is Grace Potter playing?")
        )

    def test_is_concert_timing_request_detects_specific_show_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_timing_request("When is Grace Potter playing?")
        )

    def test_find_most_relevant_faq_returns_best_match(self) -> None:
        faq_data = [
            {"question": "Concert parking", "answer": "Use the upper lot.", "embedding": [1.0, 0.0]},
            {"question": "Membership", "answer": "Members get presale.", "embedding": [0.0, 1.0]},
        ]

        with patch.object(chatbot_agent, "get_embedding", return_value=[0.9, 0.1]):
            result = chatbot_agent.find_most_relevant_faq(
                "Where should I park for concerts?",
                faq_data,
                similarity_threshold=0.1,
            )

        self.assertEqual(result["question"], "Concert parking")

    def test_find_most_relevant_faq_returns_none_when_embedding_fails(self) -> None:
        with patch.object(chatbot_agent, "get_embedding", return_value=None):
            result = chatbot_agent.find_most_relevant_faq(
                "Tell me about concerts.",
                [{"question": "Q", "answer": "A", "embedding": [1.0, 0.0]}],
            )

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
