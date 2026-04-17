from datetime import datetime
from types import SimpleNamespace
import unittest
from uuid import uuid4

from fastapi import HTTPException

from tests.helpers import load_project_modules, reset_database


modules = load_project_modules("models", "auth", "utils")
models = modules["models"]
auth = modules["auth"]
utils = modules["utils"]


class TokenServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_database(models)
        self.db = models.SessionLocal()
        self.user = models.User(
            username=f"user-{uuid4()}",
            hashed_password=utils.hash_password("password123"),
        )
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self) -> None:
        self.db.close()

    def test_create_access_token_persists_access_token(self) -> None:
        access_token = auth.TokenService.create_access_token(
            {"sub": str(self.user.id)}, self.db
        )

        verified_payload = auth.TokenService.verify_token(access_token)
        stored_token = (
            self.db.query(models.UserToken)
            .filter_by(user_id=str(self.user.id), token=access_token)
            .first()
        )

        self.assertIsNotNone(verified_payload)
        self.assertEqual(verified_payload["sub"], str(self.user.id))
        self.assertIsNotNone(stored_token)
        self.assertEqual(stored_token.token_type, "access")

    def test_create_refresh_token_persists_token(self) -> None:
        refresh_token = auth.TokenService.create_refresh_token(self.user.id, self.db)

        stored_refresh_token = (
            self.db.query(models.RefreshToken).filter_by(token=refresh_token).first()
        )

        self.assertIsNotNone(stored_refresh_token)
        self.assertEqual(stored_refresh_token.user_id, self.user.id)
        self.assertGreater(stored_refresh_token.expires_at, datetime.utcnow())

    def test_authenticate_accepts_valid_access_token(self) -> None:
        access_token = auth.TokenService.create_access_token(
            {"sub": str(self.user.id)}, self.db
        )
        credentials = SimpleNamespace(credentials=access_token)

        authenticated_user_id = auth.authenticate(credentials=credentials, db=self.db)

        self.assertEqual(authenticated_user_id, str(self.user.id))

    def test_get_user_from_api_key_accepts_api_token(self) -> None:
        api_token = "api-token-value"
        self.db.add(
            models.UserToken(user_id=self.user.id, token=api_token, token_type="api")
        )
        self.db.commit()

        original_verify_token = auth.TokenService.verify_token
        auth.TokenService.verify_token = classmethod(
            lambda cls, token: {"sub": str(self.user.id)} if token == api_token else None
        )
        try:
            user_id = auth.get_user_from_api_key(x_api_key=api_token, db=self.db)
        finally:
            auth.TokenService.verify_token = original_verify_token

        self.assertEqual(user_id, str(self.user.id))

    def test_authenticate_rejects_invalid_token(self) -> None:
        credentials = SimpleNamespace(credentials="not-a-real-token")

        with self.assertRaises(HTTPException) as context:
            auth.authenticate(credentials=credentials, db=self.db)

        self.assertEqual(context.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
