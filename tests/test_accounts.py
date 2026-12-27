import os
import tempfile
import unittest

from scriptbridge.accounts import UserStore


class TestAccounts(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.unlink(self.path)
        self.store = UserStore(self.path)

    def tearDown(self):
        if os.path.exists(self.path):
            os.unlink(self.path)

    def test_register_login_logout(self):
        token, error = self.store.register("Asha", "asha@example.com", "secret123")
        self.assertIsNone(error)
        self.assertEqual(self.store.user_for_token(token)["name"], "Asha")
        self.store.logout(token)
        self.assertIsNone(self.store.user_for_token(token))
        token, error = self.store.login("asha@example.com", "secret123")
        self.assertIsNone(error)
        self.assertIsNotNone(token)

    def test_wrong_password_and_duplicate(self):
        self.store.register("Asha", "asha@example.com", "secret123")
        _, error = self.store.login("asha@example.com", "wrong-pass")
        self.assertIsNotNone(error)
        _, error = self.store.register("Asha", "asha@example.com", "secret123")
        self.assertIsNotNone(error)

    def test_password_not_stored_plain(self):
        self.store.register("Asha", "asha@example.com", "secret123")
        with open(self.path, encoding="utf-8") as fh:
            self.assertNotIn("secret123", fh.read())

    def test_password_minimum_eight(self):
        _, error = self.store.register("Asha", "short@example.com", "1234567")
        self.assertIsNotNone(error)
        _, error = self.store.register("Asha", "short@example.com", "12345678")
        self.assertIsNone(error)

    def test_history_and_stats(self):
        token, _ = self.store.register("Asha", "asha@example.com", "secret123")
        self.store.record_search("asha@example.com", "rajdhani?", 0.74, False)
        self.store.record_search("asha@example.com", "bitcoin?", 0.19, True)
        self.store.record_document("asha@example.com")
        user = self.store.user_for_token(token)
        stats = UserStore.stats(user)
        self.assertEqual(stats["total_searches"], 2)
        self.assertEqual(stats["answered"], 1)
        self.assertEqual(stats["abstained"], 1)
        self.assertAlmostEqual(stats["avg_confidence"], 0.465)
        self.assertEqual(stats["documents_added"], 1)
        self.assertEqual(stats["recent"][0]["query"], "bitcoin?")
        self.assertIsNotNone(stats["last_active"])


if __name__ == "__main__":
    unittest.main()
