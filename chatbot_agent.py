import json
import logging
import os
from typing import Optional
from uuid import UUID

import boto3
import instructor
import openai
from atomic_agents import AtomicAgent, BasicChatInputSchema, AgentConfig
from atomic_agents.context import ChatHistory, SystemPromptGenerator
from instructor.exceptions import InstructorRetryException

from chatbot_schemas import CustomOutputSchema
from embedding_utils import get_embedding, cosine_similarity

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table("ChatbotMemory")

logger = logging.getLogger(__name__)


def find_most_relevant_faq(user_input: str, faq_data: list[dict[str, str]], similarity_threshold: float = 0.65) -> \
        Optional[dict[str, str]]:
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
        faq_embedding = faq['embedding']
        similarity = cosine_similarity(user_embedding, faq_embedding)

        if similarity > max_similarity:
            most_similar_question = faq['question']
            max_similarity = similarity
            best_faq = faq

    logger.info(f"Similarity between user input and most similar FAQ: {most_similar_question}: {max_similarity}")

    if max_similarity < similarity_threshold:
        return None

    return best_faq


def load_user_history(session_uuid: UUID) -> ChatHistory:
    """
    Load the user's chat history from DynamoDB.
    :param session_uuid: UUID for tracking a unique end-user session.
    :return: List of chat messages, or None if not found
    """
    history = ChatHistory(max_messages=10)  # Use a low number here to reduce token cost of model reasoning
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

    faq_data: list = load_faq_data('faq_cache_with_embeddings.json')

    best_faq: Optional[dict[str, str]] = find_most_relevant_faq(user_input, faq_data)

    input_schema = BasicChatInputSchema(chat_message=user_input)

    faq_answer: str = ""
    if best_faq:
        faq_answer: str = best_faq['answer']

    if history.get_message_count() == 0:
        # Initialize history with an initial message from the assistant
        initial_message = CustomOutputSchema(
            chat_message="Hello! How can I assist you today?",
            suggested_user_questions=["What can you do?", "Tell me about how you were made"],
        )
        history.add_message("assistant", initial_message)

    # OpenAI client setup using the Instructor library
    client = instructor.from_openai(openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY")))

    background = [
        "This assistant is a knowledgeable AI designed to be helpful, friendly, and informative.",
        "It provides assistance to users visiting the website of Red Butte Garden & Arboretum, a botanical Garden in Salt Lake City, Utah.",
        "Red Butte Garden also functions as popular local concert venue and is a part of the University of Utah."
    ]

    if faq_answer:
        background.append(
            f'A relevant answer from Red Butte Garden\'s concert FAQ is provided as follow. Reference it when providing your response: {faq_answer}.')

    # Custom system prompt
    system_prompt_generator = SystemPromptGenerator(
        background=background,
        steps=[
            "Analyze the user's input to understand the context and intent.",
            "Formulate a relevant and informative response based on the assistant's knowledge.",
            "Generate 3 suggested follow-up questions for the user to explore the topic further.",
        ],
        output_instructions=[
            "Provide clear, concise, and accurate information in response to user queries.",
            "Maintain a friendly and professional tone throughout the conversation.",
            "Focus answers to those that are relevant to visitors of Red Butte Garden & Arboretum. Politely decline to answer questions that are obviously not related to the botanical garden, it's event programming, or it's Outdoor Concert Series.",
            "Conclude each response with 3 relevant suggested questions for the user.",
        ],
    )

    # Agent setup with specified configuration and custom output schema
    agent = AtomicAgent[BasicChatInputSchema, CustomOutputSchema](
        config=AgentConfig(
            client=client,
            model="gpt-5-nano-2025-08-07",
            system_prompt_generator=system_prompt_generator,
            history=history
        )
    )

    # Process the user's input through the agent
    try:
        response = agent.run(input_schema)
    except InstructorRetryException as e:
        logger.error("Retry exception:", e)
        return {
            "response": "Sorry, I'm having trouble processing your request. Please try again later.",
            "suggested_questions": [],
        }

    # Display the agent's response
    print("Agent:", response.chat_message)

    # Display the suggested questions
    for i, question in enumerate(response.suggested_user_questions, 1):
        print(f"{i}. {question}")

    response_text: str = response.chat_message

    save_user_history(session_uuid, history)

    return {
        "response": response_text,
        "suggested_questions": response.suggested_user_questions,
    }
