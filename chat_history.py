from datetime import datetime, timezone
from uuid import UUID

from logging_config import setup_logger
from models import ChatSession, ChatMessage
from utils import get_db

logger = setup_logger(__name__)


async def save_conversation(session_uuid: UUID, user_input: str, agent_response: str, suggested_prompts: list[str]): 
    logger.info(f'Attempting to save:\nSession UUID: {session_uuid}\nUser input: {user_input}\nAgent Response: {agent_response}\nSuggested Prompts: {suggested_prompts}')
    
    db_session = next(get_db())

    # Ensure session_uuid is a UUID object
    if isinstance(session_uuid, str):
        session_uuid = UUID(session_uuid)

    # Try to find an existing chat session
    chat_session = db_session.query(ChatSession).filter_by(id=session_uuid).first()

    # If session doesn't exist, create it
    if not chat_session:
        chat_session = ChatSession(id=session_uuid)
        db_session.add(chat_session)
        db_session.commit()  # commit to generate session in DB

    # Create a new message
    message = ChatMessage(
        session_id=chat_session.id,
        user_input=user_input,
        agent_response=agent_response,
        agent_suggested_prompts=suggested_prompts,
        timestamp=datetime.now(timezone.utc)
    )

    db_session.add(message)
    db_session.commit()
    db_session.refresh(message)

    db_session.close()
