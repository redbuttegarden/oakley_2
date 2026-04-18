import asyncio
import os
import time
from datetime import datetime, timedelta
from uuid import UUID

from env_defaults import load_default_env
from fastapi import FastAPI, Request, HTTPException, Depends, Form
from jwt import encode
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

load_default_env()

from chat_history import save_conversation
from chatbot_agent import get_response
from auth import TokenService, authenticate, get_user_from_api_key
from models import UserToken, User, RefreshToken
from utils import get_db, hash_password, verify_password

from logging_config import setup_logger

logger = setup_logger(__name__)

logger.info("Starting Flask app...")


app = FastAPI()
ts = TokenService()


def is_testing_mode_enabled() -> bool:
    return os.environ.get("CHATBOT_TEST_MODE", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


@app.post("/refresh")
def refresh_token(refresh_token: str = Form(...), db: Session = Depends(get_db)):
    token_entry = db.query(RefreshToken).filter_by(token=refresh_token).first()
    if not token_entry or token_entry.expires_at < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    access_token = TokenService.create_access_token({"sub": token_entry.user_id}, db)
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/register")
def register(
    username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)
):
    existing_user = db.query(User).filter_by(username=username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")

    new_user = User(username=username, hashed_password=hash_password(password))
    db.add(new_user)
    db.commit()
    return {"message": "User registered successfully"}


@app.post("/generate-api-token")
def generate_api_token(
    user_id: int = Depends(authenticate), db: Session = Depends(get_db)
) -> JSONResponse:
    """
    Generate an API token for the user.
    :param user_id: Unique ID of the user
    :param db: Database session
    :return: JSONResponse object with the API token
    """
    token_payload = {"sub": str(user_id)}
    expiration = datetime.utcnow() + timedelta(days=365)  # Long-lived token
    token_payload.update({"exp": expiration.timestamp()})

    token = encode(
        token_payload, TokenService.JWT_SECRET_KEY, algorithm=TokenService.JWT_ALGORITHM
    )

    api_token = UserToken(user_id=user_id, token=token, token_type="api")
    db.add(api_token)
    db.commit()

    data = {"api_token": token}

    return JSONResponse(content=data)


@app.post("/login")
def login(
    username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)
) -> JSONResponse:
    """
    Given a valid combination of username and password, login the user and return an access token and refresh token.
    :param username: User username
    :param password: User password
    :param db: Database session
    :return: JSONResponse object with the access token, refresh token, and token type
    """
    user = db.query(User).filter_by(username=username).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    access_token = TokenService.create_access_token({"sub": str(user.id)}, db)
    refresh_token = TokenService.create_refresh_token(user.id, db)

    data = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }

    return JSONResponse(content=data)


@app.post("/chat")
async def chat(
    request: Request, user_id: int = Depends(get_user_from_api_key)
) -> JSONResponse:
    """
    Get the text input from the user and return the response from the chatbot.
    :param request: Request object containing the user's input and session UUID.
    :param user_id: Unique ID of the user associated with an API token. This will usually represent a server rather than
    an end-user.
    :return: JSONResponse object with the chatbot response
    """
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        data: dict = await request.json()
        logger.info(f"Received data: {data}")
    except Exception as e:
        logger.error("Error parsing JSON:", e)
        raise HTTPException(status_code=400, detail="Invalid JSON")

    user_input: str = data.get("message", "")
    session_uuid: UUID | None = data.get("session_uuid", None)
    if not user_input or not session_uuid:
        raise HTTPException(status_code=400, detail="Missing message or session UUID")

    # For testing purposes, return a static response so we don't burn API credits.
    if is_testing_mode_enabled():
        # Simulate the time it takes to process the user's input
        time.sleep(2.5)
        return JSONResponse(
            content={
                "response": "Testing",
                "suggested_prompts": [
                    "Let's explore more about this topic.",
                    "What else can you help me with?",
                    "Tell me what concerts are going on.",
                ],
                "messages": [
                    {
                        "kind": "final",
                        "response": "Testing",
                    }
                ],
            }
        )

    # Get the response from the chatbot
    response: dict = get_response(user_input, session_uuid)
    try:
        data: dict = {
            "response": response["response"],
            "suggested_prompts": response["suggested_prompts"],
            "messages": response.get("messages", []),
        }
        asyncio.create_task(
            save_conversation(
                session_uuid=session_uuid,
                user_input=user_input,
                agent_response=response["response"],
                suggested_prompts=response["suggested_prompts"],
            )
        )
    except KeyError:
        logger.error("Response missing required keys:", response)
        raise HTTPException(
            status_code=500,
            detail="There was a problem generating the response from the chatbot.",
        )

    return JSONResponse(content=data)
