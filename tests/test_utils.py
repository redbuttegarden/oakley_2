import unittest

from tests.helpers import load_project_modules


modules = load_project_modules("utils")
utils = modules["utils"]


class PasswordHashingTests(unittest.TestCase):
    def test_hash_password_round_trip(self) -> None:
        hashed_password = utils.hash_password("garden123")

        self.assertNotEqual(hashed_password, "garden123")
        self.assertTrue(utils.verify_password("garden123", hashed_password))

    def test_hash_password_uses_salt(self) -> None:
        first_hash = utils.hash_password("same-password")
        second_hash = utils.hash_password("same-password")

        self.assertNotEqual(first_hash, second_hash)


if __name__ == "__main__":
    unittest.main()
