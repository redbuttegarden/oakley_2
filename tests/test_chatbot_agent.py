import unittest
from unittest.mock import patch
from datetime import datetime
from html import escape
from types import SimpleNamespace
from uuid import uuid4

import pytz

from tests.helpers import load_project_modules


modules = load_project_modules(
    "chatbot_agent",
    "red_butte_site_search",
    "tools.get_concert_events_from_cache",
    stub_html_format_agent=True,
)
chatbot_agent = modules["chatbot_agent"]
red_butte_site_search = modules["red_butte_site_search"]
concert_tool_module = modules["tools.get_concert_events_from_cache"]


class ChatbotAgentMatchingTests(unittest.TestCase):
    def test_is_concert_cache_relevant_request_detects_ticket_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_cache_relevant_request("Are any concerts sold out?")
        )

    def test_is_concert_cache_relevant_request_ignores_generic_event_question(self) -> None:
        self.assertFalse(
            chatbot_agent.is_concert_cache_relevant_request("What events are coming up this weekend?")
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

    def test_build_upcoming_concert_response_can_start_after_first_result(self) -> None:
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

        response = chatbot_agent.build_upcoming_concert_response(
            search_results,
            start_index=1,
        )

        self.assertIn("After that", response["response"])
        self.assertIn("Trey Anastasio", response["response"])
        self.assertNotIn("Big Head Todd and The Monsters", response["response"])

    def test_build_concert_ticket_response_includes_link_and_sale_timing(self) -> None:
        denver = pytz.timezone("America/Denver")
        search_results = SimpleNamespace(
            results=[
                SimpleNamespace(
                    name="Grace Potter",
                    start_time=denver.localize(datetime(2026, 6, 16, 19, 0)),
                    doors_open_time=denver.localize(datetime(2026, 6, 16, 18, 0)),
                    purchaseURL="https://tickets.example.com/grace-potter",
                    is_sold_out=False,
                    status_code="notOnSale",
                    on_sale_time=denver.localize(datetime(2026, 4, 20, 19, 0)),
                    pre_sale_start_time=denver.localize(datetime(2026, 4, 20, 19, 0)),
                )
            ]
        )

        response = chatbot_agent.build_concert_ticket_response(search_results)

        self.assertIn('href="https://tickets.example.com/grace-potter"', response["response"])
        self.assertIn("Tickets are not on sale yet.", response["response"])
        self.assertIn("April 20, 2026 at 7:00 PM MDT", response["response"])

    def test_render_response_html_auto_links_plain_urls(self) -> None:
        html = chatbot_agent.render_response_html(
            "You can buy tickets here: https://tickets.example.com/grace-potter"
        )

        self.assertIn(
            '<a href="https://tickets.example.com/grace-potter"',
            html,
        )

    def test_is_upcoming_concert_request_detects_next_concert_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_upcoming_concert_request("When is the next concert at Red Butte Garden?")
        )

    def test_is_upcoming_concert_request_ignores_specific_artist_question(self) -> None:
        self.assertFalse(
            chatbot_agent.is_upcoming_concert_request("When is Grace Potter playing?")
        )

    def test_is_upcoming_concert_request_ignores_non_concert_events_prompt(self) -> None:
        self.assertFalse(
            chatbot_agent.is_upcoming_concert_request(
                "What non-concert events are coming up at Red Butte Garden?"
            )
        )

    def test_is_upcoming_concert_continuation_request_detects_after_that(self) -> None:
        self.assertTrue(
            chatbot_agent.is_upcoming_concert_continuation_request(
                "What other concerts are coming up after that?"
            )
        )

    def test_is_concert_timing_request_detects_specific_show_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_timing_request("When is Grace Potter playing?")
        )

    def test_is_concert_ticket_purchase_request_detects_buying_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_ticket_purchase_request(
                "Where can I buy tickets for Grace Potter?"
            )
        )

    def test_is_concert_sales_site_lookup_request_detects_member_presale_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_sales_site_lookup_request(
                "When is the RBG member pre-sale?"
            )
        )

    def test_is_concert_wave_request_detects_wave_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_wave_request(
                "What wave is Grace Potter in?"
            )
        )

    def test_is_concert_wave_list_request_detects_list_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_wave_list_request(
                "Which concerts are in Wave Two?"
            )
        )

    def test_is_garden_event_request_detects_non_concert_event_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_garden_event_request(
                "What classes and workshops are coming up at the Garden?"
            )
        )

    def test_is_garden_event_request_detects_explicit_non_concert_prompt(self) -> None:
        self.assertTrue(
            chatbot_agent.is_garden_event_request(
                "What non-concert events are coming up at Red Butte Garden?"
            )
        )

    def test_is_garden_event_request_ignores_concert_question(self) -> None:
        self.assertFalse(
            chatbot_agent.is_garden_event_request(
                "What concerts are coming up this summer?"
            )
        )

    def test_is_plant_request_detects_scientific_name(self) -> None:
        self.assertTrue(chatbot_agent.is_plant_request("Tell me about Rosa woodsii"))

    @patch.object(chatbot_agent, "find_routed_concert_faq", return_value=None)
    @patch.object(chatbot_agent, "load_faq_data", return_value=[])
    @patch.object(chatbot_agent, "maybe_refresh_concert_cache", return_value=None)
    @patch.object(chatbot_agent, "get_upcoming_concerts")
    def test_get_response_uses_history_for_upcoming_continuation(
        self,
        mock_get_upcoming_concerts,
        _mock_refresh,
        _mock_load_faq,
        _mock_find_faq,
    ) -> None:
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
        mock_get_upcoming_concerts.return_value = search_results
        session_uuid = uuid4()

        first_response = chatbot_agent.get_response(
            "When is the next concert?",
            session_uuid,
        )
        follow_up_response = chatbot_agent.get_response(
            "What other concerts are coming up after that?",
            session_uuid,
        )

        self.assertIn("Big Head Todd and The Monsters", first_response["response"])
        self.assertIn("Trey Anastasio", follow_up_response["response"])
        self.assertNotIn(
            "Big Head Todd and The Monsters",
            follow_up_response["response"],
        )

    def test_is_concert_wave_list_request_detects_numeric_wave_question(self) -> None:
        self.assertTrue(
            chatbot_agent.is_concert_wave_list_request(
                "Which concerts are part of wave 1?"
            )
        )

    def test_build_concert_sales_site_lookup_response_uses_official_site_match(self) -> None:
        site_match = {
            "url": "https://redbuttegarden.org/concerts/",
            "title": "Concerts | Red Butte Garden",
            "top_matches": [
                {
                    "text": "Red Butte Garden member pre-sale begins Tuesday, April 21 at 7:00 PM Mountain Time.",
                    "score": 12,
                },
                {
                    "text": "Public on-sale begins Wednesday, April 22 at 10:00 AM Mountain Time.",
                    "score": 9,
                },
            ],
        }

        response = chatbot_agent.build_concert_sales_site_lookup_response(
            "When is the RBG member pre-sale?",
            site_match,
        )

        self.assertIn("I checked the", response["response"])
        self.assertIn("member pre-sale begins Tuesday, April 21", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "status")
        self.assertEqual(response["messages"][1]["kind"], "final")

    def test_build_concert_wave_site_lookup_response_for_specific_concert(self) -> None:
        wave_data = {
            "url": "https://redbuttegarden.org/concerts/",
            "title": "Concerts | Red Butte Garden",
            "wave_sections": [
                {
                    "wave": "Wave One",
                    "summary": "Wave One Concerts May 31-July 29",
                    "sales_info": "Member Presale April 20 | Public On Sale April 24",
                    "concerts": [
                        {
                            "name": "Grace Potter",
                            "aliases": ["Grace Potter"],
                            "wave": "Wave One",
                        }
                    ],
                }
            ],
            "concerts": [
                {
                    "name": "Grace Potter",
                    "aliases": ["Grace Potter"],
                    "wave": "Wave One",
                }
            ],
        }

        response = chatbot_agent.build_concert_wave_site_lookup_response(
            "What wave is Grace Potter in?",
            wave_data,
        )

        self.assertIn("Grace Potter", response["response"])
        self.assertIn("Wave One", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "status")

    def test_build_concert_wave_site_lookup_response_for_wave_list(self) -> None:
        wave_data = {
            "url": "https://redbuttegarden.org/concerts/",
            "title": "Concerts | Red Butte Garden",
            "wave_sections": [
                {
                    "wave": "Wave Two",
                    "summary": "Wave Two Concerts July 30-September 22",
                    "sales_info": "Member Presale April 27 | Public On Sale May 1",
                    "concerts": [
                        {
                            "name": "Wynonna Judd & Melissa Etheridge",
                            "aliases": ["Wynonna Judd & Melissa Etheridge"],
                            "wave": "Wave Two",
                        },
                        {
                            "name": "Interpol",
                            "aliases": ["Interpol"],
                            "wave": "Wave Two",
                        },
                    ],
                }
            ],
            "concerts": [
                {
                    "name": "Wynonna Judd & Melissa Etheridge",
                    "aliases": ["Wynonna Judd & Melissa Etheridge"],
                    "wave": "Wave Two",
                },
                {
                    "name": "Interpol",
                    "aliases": ["Interpol"],
                    "wave": "Wave Two",
                },
            ],
        }

        response = chatbot_agent.build_concert_wave_site_lookup_response(
            "Which concerts are in Wave Two?",
            wave_data,
        )

        self.assertIn("Wynonna Judd", response["response"])
        self.assertIn("Interpol", response["response"])
        self.assertIn("<ul>", response["response"])

    def test_find_routed_concert_faq_matches_stable_policy_question(self) -> None:
        faq_data = [
            {
                "question": "Parking and Driving Directions",
                "answer": "Use the upper lot and arrive early.",
                "embedding": [0.0, 0.0],
            },
            {
                "question": "Chair and Blanket Rules",
                "answer": "Low-back chairs and blankets are allowed.",
                "embedding": [0.0, 0.0],
            },
        ]

        match = chatbot_agent.find_routed_concert_faq(
            "Where should I park for a concert?",
            faq_data,
        )

        self.assertEqual(match["question"], "Parking and Driving Directions")

    def test_find_routed_concert_faq_ignores_presale_timing_question(self) -> None:
        faq_data = [
            {
                "question": "Parking and Driving Directions",
                "answer": "Use the upper lot and arrive early.",
                "embedding": [0.0, 0.0],
            }
        ]

        match = chatbot_agent.find_routed_concert_faq(
            "When is the member pre-sale?",
            faq_data,
        )

        self.assertIsNone(match)

    def test_build_concert_faq_response_uses_faq_source_link(self) -> None:
        response = chatbot_agent.build_concert_faq_response(
            {
                "question": "Parking and Driving Directions",
                "answer": "Use the upper lot and arrive early.",
            }
        )

        self.assertIn("concert FAQ", response["response"])
        self.assertIn("Use the upper lot and arrive early.", response["response"])

    def test_get_response_uses_official_site_lookup_for_member_presale_question(self) -> None:
        with patch.object(
            chatbot_agent,
            "find_best_site_match",
            return_value={
                "url": "https://redbuttegarden.org/concerts/",
                "title": "Concerts | Red Butte Garden",
                "top_matches": [
                    {
                        "text": "Red Butte Garden member pre-sale begins Tuesday, April 21 at 7:00 PM Mountain Time.",
                        "score": 12,
                    }
                ],
            },
        ):
            response = chatbot_agent.get_response(
                "When is the RBG member pre-sale?",
                datetime.now().strftime("00000000-0000-0000-0000-%012d" % 1),
            )

        self.assertIn("member pre-sale begins Tuesday, April 21", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "status")

    def test_get_response_uses_deterministic_concert_faq_route(self) -> None:
        with patch.object(
            chatbot_agent,
            "load_faq_data",
            return_value=[
                {
                    "question": "Parking and Driving Directions",
                    "answer": "Use the upper lot and arrive early.",
                    "embedding": [0.0, 0.0],
                }
            ],
        ):
            response = chatbot_agent.get_response(
                "Where should I park for a concert?",
                datetime.now().strftime("00000000-0000-0000-0000-%012d" % 2),
            )

        self.assertIn("Use the upper lot and arrive early.", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "final")

    def test_get_response_uses_official_site_wave_lookup_for_wave_question(self) -> None:
        with patch.object(
            chatbot_agent,
            "fetch_concert_wave_data",
            return_value={
                "url": "https://redbuttegarden.org/concerts/",
                "title": "Concerts | Red Butte Garden",
                "wave_sections": [
                    {
                        "wave": "Wave One",
                        "summary": "Wave One Concerts May 31-July 29",
                        "sales_info": "Member Presale April 20 | Public On Sale April 24",
                        "concerts": [
                            {
                                "name": "Grace Potter",
                                "aliases": ["Grace Potter"],
                                "wave": "Wave One",
                            }
                        ],
                    }
                ],
                "concerts": [
                    {
                        "name": "Grace Potter",
                        "aliases": ["Grace Potter"],
                        "wave": "Wave One",
                    }
                ],
            },
        ):
            response = chatbot_agent.get_response(
                "What wave is Grace Potter in?",
                datetime.now().strftime("00000000-0000-0000-0000-%012d" % 3),
            )

        self.assertIn("Wave One", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "status")

    def test_get_response_uses_official_site_wave_lookup_for_numeric_wave_list_question(self) -> None:
        with patch.object(
            chatbot_agent,
            "fetch_concert_wave_data",
            return_value={
                "url": "https://redbuttegarden.org/concerts/",
                "title": "Concerts | Red Butte Garden",
                "wave_sections": [
                    {
                        "wave": "Wave One",
                        "summary": "Wave One Concerts May 31-July 29",
                        "sales_info": "Member Presale April 20 | Public On Sale April 24",
                        "concerts": [
                            {
                                "name": "Grace Potter",
                                "aliases": ["Grace Potter"],
                                "wave": "Wave One",
                            },
                            {
                                "name": "Trey Anastasio",
                                "aliases": ["Trey Anastasio"],
                                "wave": "Wave One",
                            },
                        ],
                    }
                ],
                "concerts": [
                    {
                        "name": "Grace Potter",
                        "aliases": ["Grace Potter"],
                        "wave": "Wave One",
                    },
                    {
                        "name": "Trey Anastasio",
                        "aliases": ["Trey Anastasio"],
                        "wave": "Wave One",
                    },
                ],
            },
        ):
            response = chatbot_agent.get_response(
                "Which concerts are part of wave 1?",
                datetime.now().strftime("00000000-0000-0000-0000-%012d" % 4),
            )

        self.assertIn("Grace Potter", response["response"])
        self.assertIn("Trey Anastasio", response["response"])
        self.assertEqual(response["messages"][0]["kind"], "status")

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


class RedButteSiteSearchTests(unittest.TestCase):
    SAMPLE_WAVE_HTML = """
    <html>
      <head><title>Concerts | Red Butte Garden</title></head>
      <body>
        <main>
          <div class="dark-blue-bg text-center white wave-info">
            <p>Wave One Concerts May 31-July 29</p>
            <p>Member Presale April 20 | Public On Sale April 24</p>
          </div>
          <div class="d-flex flex-wrap">
            <div>
              <div class="concertwrapper">
                <a title="Buy link for Grace Potter"></a>
                <div class="con-band-wrap">
                  <h3>Grace Potter</h3>
                </div>
              </div>
            </div>
            <script type="application/ld+json">{"name": "Grace Potter"}</script>
            <div>
              <div class="concertwrapper">
                <a title="Buy link for Trey Anastasio"></a>
                <div class="con-band-wrap">
                  <h3>An Acoustic Evening with</h3>
                  <h3>Trey Anastasio</h3>
                </div>
              </div>
            </div>
            <script type="application/ld+json">{"name": "Trey Anastasio"}</script>
          </div>
          <div class="dark-blue-bg text-center white wave-info">
            <p>Wave Two Concerts July 30-September 22</p>
            <p>Member Presale April 27 | Public On Sale May 1</p>
          </div>
          <div class="d-flex flex-wrap">
            <div>
              <div class="concertwrapper">
                <a title="Buy link for Interpol"></a>
                <div class="con-band-wrap">
                  <h3>Interpol</h3>
                </div>
              </div>
            </div>
            <script type="application/ld+json">{"name": "Interpol"}</script>
          </div>
        </main>
      </body>
    </html>
    """

    def test_find_best_site_match_returns_concert_page_for_presale_query(self) -> None:
        page_html = """
        <html>
          <head><title>Concerts | Red Butte Garden</title></head>
          <body>
            <main>
              <h1>Outdoor Concert Series</h1>
              <p>Red Butte Garden member pre-sale begins Tuesday, April 21 at 7:00 PM Mountain Time.</p>
              <p>Public on-sale begins Wednesday, April 22 at 10:00 AM Mountain Time.</p>
            </main>
          </body>
        </html>
        """

        class FakeResponse:
            def __init__(self, text: str) -> None:
                self.text = text

            def raise_for_status(self) -> None:
                return None

        def fake_get(url: str, timeout: float, headers: dict[str, str]):
            return FakeResponse(page_html)

        result = red_butte_site_search.find_best_site_match(
            "When is the Red Butte Garden member pre-sale?",
            candidate_urls=("https://redbuttegarden.org/concerts/",),
            request_get=fake_get,
        )

        self.assertEqual(result["url"], "https://redbuttegarden.org/concerts/")
        self.assertIn("member pre-sale begins", result["top_matches"][0]["text"])

    def test_find_best_site_match_prefers_schedule_line_over_faq_question(self) -> None:
        concerts_html = """
        <html>
          <head><title>Concerts | Red Butte Garden</title></head>
          <body>
            <main>
              <h1>Outdoor Concert Series</h1>
              <p>Red Butte Garden member pre-sale begins Tuesday, April 21 at 7:00 PM Mountain Time.</p>
              <p>Public on-sale begins Wednesday, April 22 at 10:00 AM Mountain Time.</p>
            </main>
          </body>
        </html>
        """
        faq_html = """
        <html>
          <head><title>Concert FAQ | Red Butte Garden</title></head>
          <body>
            <main>
              <div class="accordion-item">
                <button class="accordion-button">Do members get presale access?</button>
                <div class="accordion-body">Yes, members receive presale access before the public sale.</div>
              </div>
            </main>
          </body>
        </html>
        """

        class FakeResponse:
            def __init__(self, text: str) -> None:
                self.text = text

            def raise_for_status(self) -> None:
                return None

        def fake_get(url: str, timeout: float, headers: dict[str, str]):
            if url.endswith("/concerts/concert-faq/"):
                return FakeResponse(faq_html)
            return FakeResponse(concerts_html)

        result = red_butte_site_search.find_best_site_match(
            "When is the Red Butte Garden member pre-sale for the Outdoor Concert Series?",
            request_get=fake_get,
        )

        self.assertEqual(result["url"], "https://redbuttegarden.org/concerts/")
        self.assertIn("Tuesday, April 21", result["top_matches"][0]["text"])

    def test_extract_concert_wave_data_parses_wave_sections_and_concerts(self) -> None:
        wave_data = red_butte_site_search.extract_concert_wave_data(
            self.SAMPLE_WAVE_HTML
        )

        self.assertEqual(len(wave_data["wave_sections"]), 2)
        self.assertEqual(wave_data["wave_sections"][0]["wave"], "Wave One")
        self.assertEqual(wave_data["wave_sections"][1]["wave"], "Wave Two")
        self.assertEqual(wave_data["wave_sections"][0]["concerts"][0]["name"], "Grace Potter")

    def test_find_concert_wave_match_returns_specific_concert(self) -> None:
        wave_data = red_butte_site_search.extract_concert_wave_data(
            self.SAMPLE_WAVE_HTML
        )

        match = red_butte_site_search.find_concert_wave_match(
            "What wave is Trey Anastasio in?",
            wave_data,
        )

        self.assertEqual(match["wave"], "Wave One")
        self.assertIn("Trey Anastasio", match["name"])


if __name__ == "__main__":
    unittest.main()
