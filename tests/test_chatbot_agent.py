import unittest
from unittest.mock import patch

from tests.helpers import load_project_modules


modules = load_project_modules("chatbot_agent", stub_html_format_agent=True)
chatbot_agent = modules["chatbot_agent"]


class ChatbotAgentMatchingTests(unittest.TestCase):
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
