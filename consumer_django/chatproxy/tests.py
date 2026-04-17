from unittest.mock import Mock, patch

from django.test import SimpleTestCase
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


class ChatProxyViewTests(SimpleTestCase):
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
