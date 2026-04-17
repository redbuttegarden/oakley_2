import os
from uuid import uuid4

import httpx


class ChatbotServiceError(Exception):
    """Raised when the chatbot service cannot be reached or returns an error."""


class ChatbotServiceClient:
    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("CHATBOT_SERVICE_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.api_key = api_key or os.environ.get("CHATBOT_API_KEY", "replace-me")
        self.timeout = timeout

    def chat(self, message: str, session_uuid: str | None = None) -> dict:
        if not message:
            raise ValueError("message is required")

        payload = {
            "message": message,
            "session_uuid": session_uuid or str(uuid4()),
        }
        headers = {"x-api-key": self.api_key}

        try:
            response = httpx.post(
                f"{self.base_url}/chat",
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ChatbotServiceError(str(exc)) from exc

        return response.json()
