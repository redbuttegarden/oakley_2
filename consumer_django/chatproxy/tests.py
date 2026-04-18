from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings
import httpx

from .service_client import ChatbotServiceClient, ChatbotServiceError


class ChatbotServiceClientTests(SimpleTestCase):
    @patch("chatproxy.service_client.httpx.post")
    def test_chat_sends_expected_payload(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {
            "response": "Testing",
            "suggested_prompts": [],
        }
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        client = ChatbotServiceClient(
            base_url="http://chatbot.example.com",
            api_key="api-key",
        )
        response_payload = client.chat("Tell me about concerts", "session-123")

        self.assertEqual(response_payload["response"], "Testing")
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["headers"]["x-api-key"], "api-key")
        self.assertEqual(kwargs["json"]["session_uuid"], "session-123")

    @patch("chatproxy.service_client.httpx.post")
    def test_chat_raises_service_error_on_http_failure(self, mock_post):
        mock_post.side_effect = httpx.ConnectError("upstream failed")
        client = ChatbotServiceClient(base_url="http://chatbot.example.com", api_key="api-key")

        with self.assertRaises(ChatbotServiceError):
            client.chat("Tell me about plants")


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class ChatProxyViewTests(SimpleTestCase):
    def test_chat_page_renders(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Red Butte Garden &amp; Arboretum")
        self.assertContains(response, "Test Oakley here")

    @patch("chatproxy.views.ChatbotServiceClient.chat")
    def test_send_chat_returns_message_html(self, mock_chat):
        mock_chat.return_value = {
            "response": '<p>Concert gates open at 6 PM. <a href="https://tickets.example.com/show">Buy tickets</a></p>',
            "suggested_prompts": ["What can I bring?"],
            "messages": [
                {"kind": "status", "response": "<p>Checking official site...</p>"},
                {"kind": "final", "response": '<p>Concert gates open at 6 PM. <a href="https://tickets.example.com/show">Buy tickets</a></p>'},
            ],
        }

        response = self.client.post("/chat/send/", data={"message": "When do gates open?"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Oakley")
        self.assertContains(response, "Concert gates open at 6 PM.")
        self.assertContains(response, 'href="https://tickets.example.com/show"', html=False)
        self.assertContains(response, "What can I bring?")

    def test_send_chat_requires_message(self):
        response = self.client.post("/chat/send/", data={"message": "   "})

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Please enter a message before sending.", status_code=400)

    @patch("chatproxy.views.ChatbotServiceClient.chat")
    def test_proxy_returns_chatbot_response(self, mock_chat):
        mock_chat.return_value = {
            "response": "Testing",
            "suggested_prompts": ["What events are coming up?"],
        }

        response = self.client.post(
            "/chat/",
            data='{"message": "Tell me about concerts", "session_uuid": "abc"}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "Testing")

    def test_proxy_rejects_missing_message(self):
        response = self.client.post(
            "/chat/",
            data='{"session_uuid": "abc"}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "message is required")
