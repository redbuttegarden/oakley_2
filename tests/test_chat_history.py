import asyncio
import unittest
from uuid import uuid4

from tests.helpers import load_project_modules, reset_database


modules = load_project_modules("models", "chat_history")
models = modules["models"]
chat_history = modules["chat_history"]


class ChatHistoryPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_database(models)

    def test_save_conversation_creates_session_and_message(self) -> None:
        session_uuid = uuid4()

        asyncio.run(
            chat_history.save_conversation(
                session_uuid=session_uuid,
                user_input="What concerts are coming up?",
                agent_response="<p>Here are the latest concerts.</p>",
                suggested_prompts=["What about ticket prices?"],
            )
        )

        db = models.SessionLocal()
        try:
            chat_session = db.query(models.ChatSession).filter_by(id=session_uuid).first()
            messages = db.query(models.ChatMessage).filter_by(session_id=session_uuid).all()
        finally:
            db.close()

        self.assertIsNotNone(chat_session)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].user_input, "What concerts are coming up?")
        self.assertEqual(messages[0].agent_suggested_prompts, ["What about ticket prices?"])


if __name__ == "__main__":
    unittest.main()
