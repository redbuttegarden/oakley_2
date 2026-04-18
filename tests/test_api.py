import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.helpers import load_project_modules, reset_database


modules = load_project_modules("models", "app", stub_chatbot_agent=True)
models = modules["models"]
app_module = modules["app"]


class ApiEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_database(models)
        self.client = TestClient(app_module.app)

    def test_register_and_login_flow(self) -> None:
        register_response = self.client.post(
            "/register",
            data={"username": "alice", "password": "garden123"},
        )
        login_response = self.client.post(
            "/login",
            data={"username": "alice", "password": "garden123"},
        )

        self.assertEqual(register_response.status_code, 200)
        self.assertEqual(login_response.status_code, 200)
        self.assertIn("access_token", login_response.json())
        self.assertIn("refresh_token", login_response.json())

    def test_refresh_endpoint_returns_new_access_token(self) -> None:
        self.client.post("/register", data={"username": "bob", "password": "garden123"})
        login_response = self.client.post(
            "/login",
            data={"username": "bob", "password": "garden123"},
        )
        refresh_token = login_response.json()["refresh_token"]

        refresh_response = self.client.post(
            "/refresh",
            data={"refresh_token": refresh_token},
        )

        self.assertEqual(refresh_response.status_code, 200)
        self.assertIn("access_token", refresh_response.json())

    def test_generate_api_token_requires_bearer_auth(self) -> None:
        self.client.post("/register", data={"username": "carol", "password": "garden123"})
        login_response = self.client.post(
            "/login",
            data={"username": "carol", "password": "garden123"},
        )
        access_token = login_response.json()["access_token"]

        api_token_response = self.client.post(
            "/generate-api-token",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        self.assertEqual(api_token_response.status_code, 200)
        self.assertIn("api_token", api_token_response.json())

    def test_chat_returns_static_testing_response_for_valid_api_key(self) -> None:
        self.client.post("/register", data={"username": "dave", "password": "garden123"})
        login_response = self.client.post(
            "/login",
            data={"username": "dave", "password": "garden123"},
        )
        access_token = login_response.json()["access_token"]
        api_token_response = self.client.post(
            "/generate-api-token",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        api_token = api_token_response.json()["api_token"]

        with patch.object(app_module.time, "sleep", return_value=None):
            chat_response = self.client.post(
                "/chat",
                headers={"x-api-key": api_token},
                json={
                    "message": "What concerts are happening this summer?",
                    "session_uuid": str(uuid4()),
                },
            )

        self.assertEqual(chat_response.status_code, 200)
        self.assertEqual(chat_response.json()["response"], "Testing")
        self.assertEqual(len(chat_response.json()["suggested_prompts"]), 3)
        self.assertEqual(chat_response.json()["messages"][0]["kind"], "final")

    def test_chat_requires_message_and_session_uuid(self) -> None:
        self.client.post("/register", data={"username": "erin", "password": "garden123"})
        login_response = self.client.post(
            "/login",
            data={"username": "erin", "password": "garden123"},
        )
        access_token = login_response.json()["access_token"]
        api_token_response = self.client.post(
            "/generate-api-token",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        api_token = api_token_response.json()["api_token"]

        invalid_response = self.client.post(
            "/chat",
            headers={"x-api-key": api_token},
            json={"message": "Missing session UUID"},
        )

        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(invalid_response.json()["detail"], "Missing message or session UUID")


if __name__ == "__main__":
    unittest.main()
