import unittest
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch

from tests.helpers import load_project_modules


modules = load_project_modules(
    "chatbot_agent",
    "tools.get_red_butte_garden_events",
    "tools.get_red_butte_plants",
    stub_html_format_agent=True,
)
chatbot_agent = modules["chatbot_agent"]
garden_event_tools = modules["tools.get_red_butte_garden_events"]
plant_tools = modules["tools.get_red_butte_plants"]


class PromptSmokeTests(unittest.TestCase):
    @patch.object(chatbot_agent, "find_routed_concert_faq", return_value=None)
    @patch.object(chatbot_agent, "load_faq_data", return_value=[])
    @patch.object(chatbot_agent, "maybe_refresh_concert_cache", return_value=None)
    @patch.object(chatbot_agent.AtomicAgent, "run")
    @patch.object(chatbot_agent.GardenEventSearchTool, "run")
    def test_non_concert_events_prompt_uses_garden_event_search(
        self,
        mock_garden_event_search,
        mock_agent_run,
        _mock_refresh,
        _mock_load_faq,
        _mock_find_faq,
    ) -> None:
        mock_garden_event_search.return_value = (
            garden_event_tools.GardenEventSearchToolOutputSchema(
                query="What non-concert events are coming up at Red Butte Garden?",
                upcoming_only=True,
                count=1,
                results=[
                    {
                        "title": "Botanical Watercolor Class",
                        "page_type": "event_page",
                        "location": "Orangerie",
                        "url": "https://redbuttegarden.org/events/watercolor/",
                    }
                ],
            )
        )
        mock_agent_run.return_value = SimpleNamespace(
            chat_message=(
                "A Botanical Watercolor Class is coming up at Red Butte Garden in the Orangerie."
            ),
            suggested_user_prompts=[
                "What other classes are coming up?",
                "Where is that event happening?",
                "How do I register for that?",
            ],
        )

        response = chatbot_agent.get_response(
            "What non-concert events are coming up at Red Butte Garden?",
            uuid4(),
        )

        self.assertIn("Botanical Watercolor Class", response["response"])
        mock_garden_event_search.assert_called_once()
        self.assertEqual(
            mock_garden_event_search.call_args.args[0].query,
            "What non-concert events are coming up at Red Butte Garden?",
        )

    @patch.object(chatbot_agent, "find_routed_concert_faq", return_value=None)
    @patch.object(chatbot_agent, "load_faq_data", return_value=[])
    @patch.object(chatbot_agent, "maybe_refresh_concert_cache", return_value=None)
    @patch.object(chatbot_agent.AtomicAgent, "run")
    @patch.object(chatbot_agent.PlantKnowledgeSearchTool, "run")
    def test_species_prompt_uses_plant_search(
        self,
        mock_plant_search,
        mock_agent_run,
        _mock_refresh,
        _mock_load_faq,
        _mock_find_faq,
    ) -> None:
        mock_plant_search.return_value = plant_tools.PlantKnowledgeSearchToolOutputSchema(
            query="Tell me about Rosa woodsii",
            in_bloom=False,
            families=[{"name": "Rosaceae"}],
            genera=[{"name": "Rosa"}],
            species=[
                {
                    "full_name": "Rosa woodsii",
                    "vernacular_name": "Woods rose",
                    "habit": "Shrub",
                    "url": "https://redbuttegarden.org/plants/species/1/",
                }
            ],
            collections=[{"plant_id": "RG-42"}],
            garden_areas=[{"name": "Rose Garden"}],
            bloom_events=[],
            species_images=[],
            locations=[],
            counts={"species": 1},
        )
        mock_agent_run.return_value = SimpleNamespace(
            chat_message="Rosa woodsii, or Woods rose, is a shrub in the rose family.",
            suggested_user_prompts=[
                "Is it blooming right now?",
                "Where can I find it in the Garden?",
                "What other roses do you have?",
            ],
        )

        response = chatbot_agent.get_response("Tell me about Rosa woodsii", uuid4())

        self.assertIn("Rosa woodsii", response["response"])
        mock_plant_search.assert_called_once()
        self.assertEqual(mock_plant_search.call_args.args[0].query, "Tell me about Rosa woodsii")
        self.assertFalse(mock_plant_search.call_args.args[0].in_bloom)

    @patch.object(chatbot_agent, "find_routed_concert_faq", return_value=None)
    @patch.object(chatbot_agent, "load_faq_data", return_value=[])
    @patch.object(chatbot_agent, "maybe_refresh_concert_cache", return_value=None)
    @patch.object(chatbot_agent.AtomicAgent, "run")
    @patch.object(chatbot_agent.PlantKnowledgeSearchTool, "run")
    def test_bloom_prompt_uses_in_bloom_search(
        self,
        mock_plant_search,
        mock_agent_run,
        _mock_refresh,
        _mock_load_faq,
        _mock_find_faq,
    ) -> None:
        mock_plant_search.return_value = plant_tools.PlantKnowledgeSearchToolOutputSchema(
            query="",
            in_bloom=True,
            families=[],
            genera=[],
            species=[{"full_name": "Rosa woodsii"}],
            collections=[],
            garden_areas=[{"name": "Rose Garden"}],
            bloom_events=[{"title": "Rose Bloom Watch"}],
            species_images=[],
            locations=[],
            counts={"bloom_events": 1, "species": 1},
        )
        mock_agent_run.return_value = SimpleNamespace(
            chat_message="Rose Bloom Watch is active right now, including Rosa woodsii in the Rose Garden.",
            suggested_user_prompts=[
                "What else is blooming right now?",
                "Where is the Rose Garden?",
                "Tell me more about Rosa woodsii.",
            ],
        )

        response = chatbot_agent.get_response("What plants are blooming right now?", uuid4())

        self.assertIn("Rose Bloom Watch", response["response"])
        mock_plant_search.assert_called_once()
        self.assertTrue(mock_plant_search.call_args.args[0].in_bloom)
        self.assertEqual(mock_plant_search.call_args.args[0].query, "")
