from datetime import date
import json
import os
from typing import Optional
from uuid import UUID

import boto3
import instructor
import openai
from atomic_agents import AtomicAgent, BasicChatInputSchema, AgentConfig
from atomic_agents.context import (
    ChatHistory,
    SystemPromptGenerator,
    BaseDynamicContextProvider,
)
from instructor.exceptions import InstructorRetryException

from chatbot_schemas import CustomOutputSchema, ConcertInfoOutputSchema
from embedding_utils import get_embedding, cosine_similarity

from tools.get_concert_events_from_cache import (
    ConcertCacheSearchTool,
    ConcertCacheSearchToolConfig,
    ConcertCacheToolInputSchema,
    ConcertCacheSearchToolOutputSchema,
)
from logging_config import setup_logger
from html_format_agent import html_format_agent

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table("ChatbotMemory")

FAQ_SIMILARITY_THRESHOLD = 0.4

logger = setup_logger(__name__)



class ConcertCacheSearchResultsProvider(BaseDynamicContextProvider):
    def __init__(
        self, title: str, search_results: ConcertCacheSearchToolOutputSchema | Exception
    ):
        super().__init__(title=title)
        self.search_results = search_results

    def get_info(self) -> str:
        return f"{self.title}: {self.search_results}"


def find_most_relevant_faq(
    user_input: str,
    faq_data: list[dict[str, str]],
    similarity_threshold: float = FAQ_SIMILARITY_THRESHOLD,
) -> Optional[dict[str, str]]:
    """
    Given a user input and a list of FAQ data, find the most relevant FAQ item and return it.
    :param similarity_threshold: Threshold for similarity between user input and FAQ data
    :param user_input: String input from the user
    :param faq_data: List representing JSON object of FAQ data
    :return: Best matching FAQ item, or None if no match is found
    """
    user_embedding = get_embedding(user_input)
    most_similar_question = None
    max_similarity = -1
    best_faq = None

    if user_embedding is None:
        return None

    for faq in faq_data:
        faq_embedding = faq["embedding"]
        similarity = cosine_similarity(user_embedding, faq_embedding)

        if similarity > max_similarity:
            most_similar_question = faq["question"]
            max_similarity = similarity
            best_faq = faq

    logger.info(
        f"Similarity between user input and most similar FAQ: {most_similar_question}: {max_similarity}"
    )

    if max_similarity < similarity_threshold:
        return None

    return best_faq


def load_user_history(session_uuid: UUID) -> ChatHistory:
    """
    Load the user's chat history from DynamoDB.
    :param session_uuid: UUID for tracking a unique end-user session.
    :return: List of chat messages, or None if not found
    """
    history = ChatHistory(
        max_messages=10
    )  # Use a low number here to reduce token cost of model reasoning
    response = table.get_item(Key={"session_uuid": session_uuid})
    serialized_history = response.get("Item", {}).get("history", None)

    if serialized_history:
        history.load(serialized_history)
        return history
    else:
        return history


def save_user_history(session_uuid: UUID, history: ChatHistory) -> None:
    """
    Save the user's chat history to DynamoDB.
    :param session_uuid: UUID for tracking a unique end-user session.
    :param history: Chat history to save
    """
    table.put_item(Item={"session_uuid": session_uuid, "history": history.dump()})


def load_faq_data(faq_file_path: str) -> list:
    """
    Load the cache of FAQ data from a JSON file.
    :param faq_file_path: File path to the FAQ JSON file
    :return: List representing JSON object of FAQ data
    """
    with open(faq_file_path) as f:
        faq_data = json.load(f)
    return faq_data


def get_response(user_input: str, session_uuid: UUID) -> dict[str, str]:
    """
    Given a user input, return a response from the chatbot.
    :param session_uuid: UUID for tracking a unique end-user session.
    :param user_input: Text input from the user
    :return: String response from the chatbot
    """
    # History setup
    history: ChatHistory = load_user_history(session_uuid)
    print("User history:", history.get_history())

    # Initialize the ConcertCacheSearchTool
    concert_cache_search_tool = ConcertCacheSearchTool(
        config=ConcertCacheSearchToolConfig(max_results=5)
    )

    # OpenAI client setup using the Instructor library
    client = instructor.from_openai(openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY")))

    # Custom system prompt
    concert_info_system_prompt_generator = SystemPromptGenerator(
        background=[
            "This assistant is a knowledgeable AI designed to extract the names and dates of concerts from given input.",
            "It the input is provided by users visiting the website of Red Butte Garden & Arboretum, a botanical Garden in Salt Lake City, Utah.",
            "Red Butte Garden is a concert venue.",
        ],
        steps=[
            "Analyze the user's input to understand the context and intent.",
            "Extract the names of any concerts that were mentioned by the user.",
        ],
        output_instructions=[
            "Respond with only the name of the concert mentioned by the user",
        ],
    )

    # Use the ConcertInfoAgent to extract the name of any concerts and dates in the user input
    concert_info_agent = AtomicAgent[BasicChatInputSchema, ConcertInfoOutputSchema](
        config=AgentConfig(
            client=client,
            model="gpt-5.4-nano-2026-03-17",
            system_prompt_generator=concert_info_system_prompt_generator,
            history=history,
            model_api_parameters={
                "store": True,
            }
        )
    )

    input_schema = BasicChatInputSchema(chat_message=user_input)

    # Process the user's input through the agent
    try:
        concert_info_agent_response = concert_info_agent.run(input_schema)
        logger.info(f"Concert Cache Info Agent Response: {concert_info_agent_response}")
    except InstructorRetryException as e:
        logger.error("Concert Cache Info Agent Retry exception:", e)

    # Perform searches using the generated queries
    try:
        concert_cache_search_input = ConcertCacheToolInputSchema(
            name=concert_info_agent_response.concert_name
        )
    except KeyError as e:
        logger.error(
            f"Error trying to access concert name from output of Concert Cache Info Agent: {e}"
        )

    if concert_cache_search_input:
        try:
            search_results = concert_cache_search_tool.run(concert_cache_search_input)
            logger.info(f"Concert cache search results: {search_results}")
            search_results_provider = ConcertCacheSearchResultsProvider(
                "Concert Info Search Results", search_results
            )
        except Exception as e:
            logger.warning(f"Concert cache search failed: {e}")
            search_results_provider = ConcertCacheSearchResultsProvider(
                "Search Failed", e
            )

    faq_data: list = load_faq_data("cache/faq_cache_with_embeddings.json")

    best_faq: Optional[dict[str, str]] = find_most_relevant_faq(user_input, faq_data)

    faq_answer: str = ""
    if best_faq:
        faq_answer: str = best_faq["answer"]

    if history.get_message_count() == 0:
        # Initialize history with an initial message from the assistant
        initial_message = CustomOutputSchema(
            chat_message="Hello! How can I assist you today?",
            suggested_user_prompts=[
                "What can you do?",
                "Tell me about how you were made",
            ],
        )
        history.add_message("assistant", initial_message)

    
    # Get today's date
    today = date.today()

    # Convert to string
    todays_date_string = today.strftime("%Y-%m-%d")  # Format: '2025-08-20'


    background = [
        "You are a knowledgeable AI agent designed to be helpful, friendly, and informative.",
        "You provides assistance to users visiting the website of Red Butte Garden & Arboretum, a botanical Garden in Salt Lake City, Utah.",
        "Red Butte Garden functions as popular local concert venue and is a part of the University of Utah.",
        "You do not have any capabilities other than providing information about Red Butte Garden and it's events",
        f"""Red Butte Garden is open seven days a week unless otherwise noted. Garden hours change seasonally.

*On dates that concerts are scheduled, the Garden will close at 5pm.

    January-February 10am-5pm
    March 9am-5pm
    April 9am-7:30pm
    May-August 9am-9pm*
        Thursdays, May-Aug 7am-9pm*
    September 9am-7:30pm*
    October-December 9am-5pm

The Garden is closed on Thanksgiving Day and December 24-January 1.

Today is {todays_date_string}
""",
    ]

    if faq_answer:
        background.append(
            f"A relevant answer from Red Butte Garden's concert FAQ is provided as follows: {faq_answer}."
        )

    # Custom system prompt
    system_prompt_generator = SystemPromptGenerator(
        background=background,
        steps=[
            "Analyze the user's input to understand the context and intent.",
            "Use any context provided by Concert Info Search Results to get the latest information about Red Butte Garden's concert events",
            "Formulate a relevant and informative response based on the assistant's knowledge.",
            "Generate 3 suggested follow-up prompts for the user to explore the topic further.",
        ],
        output_instructions=[
            "Provide clear, concise, and accurate information in response to user queries.",
            "Do not offer to perform additional tasks",
            "Maintain a friendly and professional tone throughout the conversation.",
            "Focus answers to those that are relevant to visitors of Red Butte Garden & Arboretum. Politely decline to answer questions that are obviously not related to the botanical garden, it's event programming, or it's Outdoor Concert Series.",
            "Conclude each response with 3 relevant suggested follow-up prompts. Phrase the prompts as if they were being asked by the user.",
        ],
        context_providers={
            "Latest concert information search results": search_results_provider
        },
    )

    # Agent setup with specified configuration and custom output schema
    agent = AtomicAgent[BasicChatInputSchema, CustomOutputSchema](
        config=AgentConfig(
            client=client,
            model="gpt-5.4-nano-2026-03-17",
            system_prompt_generator=system_prompt_generator,
            history=history,
            model_api_parameters={
                "store": True,
            }
        )
    )

    # Process the user's input through the agent
    try:
        response = agent.run(input_schema)
    except InstructorRetryException as e:
        logger.error("Retry exception:", e)
        return {
            "response": "Sorry, I'm having trouble processing your request. Please try again later.",
            "suggested_prompts": [],
        }

    # Display the agent's response
    logger.info(f"Agent: {response.chat_message}")

    # Display the suggested prompts
    for i, prompt in enumerate(response.suggested_user_prompts, 1):
        logger.info(f"{i}. {prompt}")

    response_text: str = response.chat_message

    save_user_history(session_uuid, history)

    # Convert the response message to HTML
    html_agent_input_schema = BasicChatInputSchema(chat_message=response_text)
    html_response = html_format_agent.run(html_agent_input_schema)

    response_html : str = html_response.chat_message

    logger.info(f'HTML conversion response: {response_html}')

    return {
        "response": response_html,
        "suggested_prompts": response.suggested_user_prompts,
    }
