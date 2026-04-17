import os
from atomic_agents import (
    AgentConfig,
    AtomicAgent,
    BasicChatInputSchema,
    BasicChatOutputSchema,
)
from atomic_agents.context import SystemPromptGenerator
from env_defaults import load_default_env
import instructor
import openai

load_default_env()

client = instructor.from_openai(openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY")))


system_prompt_generator = SystemPromptGenerator(
    background=["You are an HTML expert"],
    steps=[
        "Convert the input into simple, concise and valid HTML",
    ],
    output_instructions=[
        "Convert the input into simple, concise, and valid HTML",
        "Preserve the conversational tone of the response in the generated HTML",
    ],
)

html_format_agent = AtomicAgent[BasicChatInputSchema, BasicChatOutputSchema](
    config=AgentConfig(
        client=client,
        model="gpt-5.4-nano-2026-03-17",
        system_prompt_generator=system_prompt_generator,
    )
)
