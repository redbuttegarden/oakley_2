import os
import uuid
from datetime import datetime, timedelta

from typing import TypedDict, Optional, Dict, Any

from env_defaults import load_default_env
from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import encode, decode, PyJWTError
from sqlalchemy.orm import Session

load_default_env()

from models import UserToken, RefreshToken
from utils import get_db

SECRET_KEY = os.environ["SECRET_KEY"]

security = HTTPBearer()


def authenticate(
        credentials: HTTPAuthorizationCredentials = Depends(security),
        db: Session = Depends(get_db)
):
    token = credentials.credentials
    user_data = TokenService.verify_token(token)
    if not user_data:
        raise HTTPException(status_code=403, detail="Invalid or expired token")

    user_id = user_data.get("sub")
    if not user_id:
        raise HTTPException(status_code=400, detail="Token missing user identifier")

    db_token = db.query(UserToken).filter_by(user_id=user_id, token=token).first()
    if not db_token or db_token.token_type not in ["access", "api"]:
        raise HTTPException(status_code=403, detail="Token not recognized or not permitted")

    return user_id


def get_user_from_api_key(
        x_api_key: str = Header(...),
        db: Session = Depends(get_db)
) -> int:
    # Verify and decode the token
    user_data = TokenService.verify_token(x_api_key)
    if not user_data:
        raise HTTPException(status_code=403, detail="Invalid or expired API token")

    user_id = user_data.get("sub")
    if not user_id:
        raise HTTPException(status_code=400, detail="Token missing user identifier")

    # Check if token exists in DB and is of type 'api'
    db_token = db.query(UserToken).filter_by(user_id=user_id, token=x_api_key, token_type="api").first()
    if not db_token:
        raise HTTPException(status_code=403, detail="API token not recognized or not permitted")

    return user_id


class TokenData(TypedDict):
    exp: datetime


class TokenService:
    # Configuration constants
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_SECRET_KEY: str = SECRET_KEY
    JWT_ALGORITHM: str = "HS256"

    @staticmethod
    def _calculate_token_expiration(minutes: int) -> datetime:
        """Calculate the access token expiration timestamp"""
        return datetime.utcnow() + timedelta(minutes=minutes)

    @staticmethod
    def _calculate_refresh_expiration(days: int) -> datetime:
        """Calculate the refresh token expiration timestamp"""
        return datetime.utcnow() + timedelta(days=days)

    @classmethod
    def verify_token(cls, token: str) -> Optional[Dict[str, Any]]:
        """
        Verify and decode the JWT token.

        Args:
            token: The JWT token string to verify

        Returns:
            Optional[Dict[str, Any]]: Decoded token payload if valid, None if invalid

        Raises:
            jwt.ExpiredSignatureError: If token has expired
            jwt.InvalidTokenError: If token is invalid
        """
        try:
            payload = decode(
                token,
                cls.JWT_SECRET_KEY,
                algorithms=[cls.JWT_ALGORITHM]
            )

            # Verify token hasn't expired
            if payload.get("exp") and datetime.utcnow().timestamp() > payload["exp"]:
                return None

            return payload

        except PyJWTError as e:
            print(f"JWT decode error: {e}")
            return None

    @classmethod
    def create_access_token(cls, payload_data: dict, db: Session) -> str:
        token_payload = payload_data.copy()
        expiration = cls._calculate_token_expiration(cls.ACCESS_TOKEN_EXPIRE_MINUTES)
        token_payload.update({"exp": expiration.timestamp()})

        token = encode(token_payload, cls.JWT_SECRET_KEY, algorithm=cls.JWT_ALGORITHM)

        user_id = payload_data.get("sub")
        if user_id:
            db_token = UserToken(user_id=user_id, token=token)
            db.add(db_token)
            db.commit()

        return token

    @classmethod
    def create_refresh_token(cls, user_id: int, db: Session) -> str:
        # Generate a unique token string
        token = str(uuid.uuid4())

        # Calculate expiration
        expires_at = cls._calculate_refresh_expiration(cls.REFRESH_TOKEN_EXPIRE_DAYS)

        # Create and store the token
        refresh_token = RefreshToken(
            user_id=user_id,
            token=token,
            expires_at=expires_at
        )
        db.add(refresh_token)
        db.commit()

        return token
