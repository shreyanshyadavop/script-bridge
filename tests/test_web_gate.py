import http.client
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode

import app
from scriptbridge.accounts import UserStore


class TestLoginGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.unlink(cls.path)
        cls.old_store = app.STORE
        app.STORE = UserStore(cls.path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        app.STORE = cls.old_store
        if os.path.exists(cls.path):
            os.unlink(cls.path)

    def request(self, method, path, body=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=urlencode(body) if body else None, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        result = resp.status, resp.getheader("Location"), resp.getheader("Set-Cookie"), text
        conn.close()
        return result

    def test_guest_root_redirects_to_login(self):
        status, location, _, _ = self.request("GET", "/")
        self.assertEqual((status, location), (302, "/login"))

    def test_login_page_has_no_app_ui(self):
        status, _, _, text = self.request("GET", "/login")
        self.assertEqual(status, 200)
        self.assertNotIn("Ask a question", text)
        self.assertNotIn("Add your own document", text)
        self.assertNotIn("Your dashboard", text)

    def test_guest_cannot_ask_or_add(self):
        for path, body in [("/ask", {"q": "rajdhani?"}),
                           ("/add", {"title": "t", "text": "x"})]:
            status, location, _, _ = self.request("POST", path, body)
            self.assertEqual((status, location), (302, "/login"))

    def test_logged_in_user_reaches_app(self):
        status, location, cookie, _ = self.request(
            "POST", "/register",
            {"name": "Asha", "email": "gate@example.com", "password": "secret1"})
        self.assertEqual((status, location), (302, "/"))
        status, _, _, text = self.request("GET", "/", cookie=cookie.split(";")[0])
        self.assertEqual(status, 200)
        self.assertIn("Ask a question", text)


if __name__ == "__main__":
    unittest.main()
