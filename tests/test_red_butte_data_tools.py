import os
import unittest
from unittest.mock import Mock, patch

from tests.helpers import load_project_modules


modules = load_project_modules(
    "tools.get_red_butte_garden_events",
    "tools.get_red_butte_plants",
)
garden_event_tools = modules["tools.get_red_butte_garden_events"]
plant_tools = modules["tools.get_red_butte_plants"]


class RedButteDataToolTests(unittest.TestCase):
    @patch("tools.get_red_butte_garden_events.requests.get")
    def test_garden_event_tool_calls_expected_endpoint(self, mock_get) -> None:
        os.environ["RED_BUTTE_DATA_API_BASE_URL"] = "http://web:8000/oakley-chat/data"
        os.environ["RED_BUTTE_DATA_API_KEY"] = "shared-secret"

        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "query": "watercolor class",
            "upcoming_only": True,
            "count": 1,
            "results": [{"title": "Botanical Watercolor Class"}],
        }
        mock_get.return_value = mock_response

        tool = garden_event_tools.GardenEventSearchTool()
        result = tool.run(
            garden_event_tools.GardenEventSearchToolInputSchema(
                query="watercolor class"
            )
        )

        self.assertEqual(result.count, 1)
        self.assertEqual(result.results[0]["title"], "Botanical Watercolor Class")
        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs["headers"]["x-api-key"], "shared-secret")
        self.assertEqual(kwargs["params"]["q"], "watercolor class")

    @patch("tools.get_red_butte_plants.requests.get")
    def test_plant_knowledge_tool_calls_expected_endpoint(self, mock_get) -> None:
        os.environ["RED_BUTTE_DATA_API_BASE_URL"] = "http://web:8000/oakley-chat/data"
        os.environ["RED_BUTTE_DATA_API_KEY"] = "shared-secret"

        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "query": "rose",
            "in_bloom": True,
            "families": [{"name": "Rosaceae"}],
            "genera": [{"name": "Rosa"}],
            "species": [{"full_name": "Rosa woodsii"}],
            "collections": [{"plant_id": "RG-42"}],
            "garden_areas": [{"name": "Rose Garden"}],
            "bloom_events": [{"title": "Rose Bloom Watch"}],
            "species_images": [],
            "locations": [],
            "counts": {"species": 1},
        }
        mock_get.return_value = mock_response

        tool = plant_tools.PlantKnowledgeSearchTool()
        result = tool.run(
            plant_tools.PlantKnowledgeSearchToolInputSchema(
                query="rose",
                in_bloom=True,
            )
        )

        self.assertTrue(result.in_bloom)
        self.assertEqual(result.species[0]["full_name"], "Rosa woodsii")
        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs["params"]["q"], "rose")
        self.assertEqual(kwargs["params"]["in_bloom"], "true")
