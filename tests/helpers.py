from __future__ import annotations

import importlib
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_DB_PATH = PROJECT_ROOT / "tests" / ".test_suite.sqlite3"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_PATH}"
TEST_ENV = {
    "SECRET_KEY": "test-secret-key",
    "OPENAI_API_KEY": "test-openai-key",
    "CHATBOT_TEST_MODE": "true",
    "DATABASE_URL": TEST_DATABASE_URL,
    "AWS_EC2_METADATA_DISABLED": "true",
}
PROJECT_MODULES = (
    "app",
    "auth",
    "chat_history",
    "chatbot_agent",
    "chatbot_schemas",
    "embedding_utils",
    "generate_concert_event_cache",
    "generate_faq_cache",
    "html_format_agent",
    "logging_config",
    "models",
    "red_butte_site_search",
    "tools",
    "tools.get_concert_events_from_cache",
    "utils",
)


class FakeDynamoTable:
    def __init__(self) -> None:
        self.storage: dict[str, dict] = {}

    def get_item(self, Key: dict) -> dict:
        session_uuid = str(Key["session_uuid"])
        if session_uuid not in self.storage:
            return {}
        return {"Item": self.storage[session_uuid]}

    def put_item(self, Item: dict) -> dict:
        session_uuid = str(Item["session_uuid"])
        self.storage[session_uuid] = Item
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}


class FakeDynamoResource:
    def __init__(self) -> None:
        self.tables: dict[str, FakeDynamoTable] = {}

    def Table(self, name: str) -> FakeDynamoTable:
        if name not in self.tables:
            self.tables[name] = FakeDynamoTable()
        return self.tables[name]


def clear_project_modules() -> None:
    for module_name in list(sys.modules):
        if module_name in PROJECT_MODULES or module_name.startswith("tools."):
            sys.modules.pop(module_name, None)


def build_fake_html_format_module() -> ModuleType:
    fake_module = ModuleType("html_format_agent")

    class FakeHtmlFormatAgent:
        def run(self, input_schema):
            return SimpleNamespace(chat_message=input_schema.chat_message)

    fake_module.html_format_agent = FakeHtmlFormatAgent()
    return fake_module


def build_fake_chatbot_agent_module() -> ModuleType:
    fake_module = ModuleType("chatbot_agent")
    fake_module.get_response = lambda user_input, session_uuid: {
        "response": "Testing",
        "suggested_prompts": [
            "Let's explore more about this topic.",
            "What else can you help me with?",
            "Tell me what concerts are going on.",
        ],
        "messages": [{"kind": "final", "response": "Testing"}],
    }
    return fake_module


def load_project_modules(
    *module_names: str,
    stub_html_format_agent: bool = False,
    stub_chatbot_agent: bool = False,
) -> dict[str, object]:
    TEST_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    clear_project_modules()
    fake_dynamo = FakeDynamoResource()
    os.environ.update(TEST_ENV)

    with ExitStack() as stack:
        stack.enter_context(patch("boto3.resource", return_value=fake_dynamo))
        stack.enter_context(patch("openai.OpenAI", return_value=Mock(name="OpenAIClient")))
        stack.enter_context(
            patch("instructor.from_openai", return_value=Mock(name="InstructorClient"))
        )
        if stub_html_format_agent:
            sys.modules["html_format_agent"] = build_fake_html_format_module()
        if stub_chatbot_agent:
            sys.modules["chatbot_agent"] = build_fake_chatbot_agent_module()

        loaded_modules: dict[str, object] = {}
        for module_name in module_names:
            loaded_modules[module_name] = importlib.import_module(module_name)

    return loaded_modules


def reset_database(models_module) -> None:
    models_module.Base.metadata.drop_all(bind=models_module.engine)
    models_module.Base.metadata.create_all(bind=models_module.engine)
