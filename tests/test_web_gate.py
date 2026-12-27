import http.client
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode

import app
from scriptbridge.accounts import UserStore
from scriptbridge.cli import build_demo


class TestLoginGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.unlink(cls.path)
        cls.old_store = app.STORE
        cls.old_engine = app.ENGINE
        app.STORE = UserStore(cls.path)
        app.ENGINE = build_demo()
        app._login_failures.clear()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        app.STORE = cls.old_store
        app.ENGINE = cls.old_engine
        app._login_failures.clear()
        if os.path.exists(cls.path):
            os.unlink(cls.path)

    def request(self, method, path, body=None, cookie=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=urlencode(body) if body else None, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        result = resp.status, resp.getheader("Location"), resp.getheader("Set-Cookie"), text
        conn.close()
        return result

    def test_guest_sees_login_required_not_usable_ask(self):
        status, _, _, text = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Login required", text)
        self.assertNotIn('action="/ask"', text)
        self.assertNotIn('action="/add"', text)
        # No auth forms on the homepage either; auth is on separate pages.
        self.assertNotIn('type="password"', text)
        self.assertNotIn('action="/login"', text)
        self.assertNotIn('action="/register"', text)
        self.assertIn('href="/login"', text)
        self.assertIn('href="/register"', text)

    def test_auth_pages_are_standalone(self):
        for path, action in [("/login", 'action="/login"'),
                             ("/register", 'action="/register"')]:
            status, _, _, text = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(action, text)
            self.assertNotIn("Ask a question", text)
            self.assertNotIn("Add your own document", text)
            self.assertNotIn("Your dashboard", text)
            self.assertNotIn('action="/ask"', text)

    def test_guest_cannot_ask_or_add(self):
        for path, body in [("/ask", {"q": "rajdhani?"}),
                           ("/add", {"title": "t", "text": "x"})]:
            status, location, _, _ = self.request("POST", path, body)
            self.assertEqual((status, location), (302, "/login"))

    def test_logged_in_user_reaches_app(self):
        status, location, cookie, _ = self.request(
            "POST", "/register",
            {"name": "Asha", "email": "gate@example.com", "password": "secret123"})
        self.assertEqual((status, location), (302, "/"))
        status, _, _, text = self.request("GET", "/", cookie=cookie.split(";")[0])
        self.assertEqual(status, 200)
        self.assertIn("Ask a question", text)
        self.assertNotIn('type="password"', text)  # no auth form on homepage

    def _register(self, email):
        status, _, cookie, _ = self.request(
            "POST", "/register",
            {"name": "User", "email": email, "password": "secret123"})
        self.assertEqual(status, 302)
        return cookie.split(";")[0]

    def test_documents_are_private_per_user(self):
        cookie_a = self._register("owner-a@example.com")
        cookie_b = self._register("owner-b@example.com")
        status, _, _, _ = self.request(
            "POST", "/add",
            {"title": "गुप्त नोट", "text": "मेरा गुप्त कोड शब्द ज़ेबरा है।"},
            cookie=cookie_a)
        self.assertEqual(status, 200)
        _, _, _, text_a = self.request(
            "POST", "/ask", {"q": "gupt code shabd kya hai?"}, cookie=cookie_a)
        self.assertIn("ज़ेबरा", text_a)
        _, _, _, text_b = self.request(
            "POST", "/ask", {"q": "gupt code shabd kya hai?"}, cookie=cookie_b)
        self.assertNotIn("ज़ेबरा", text_b)
        self.assertNotIn("गुप्त नोट", text_b)
        # Shared sample corpus is still searchable by B.
        _, _, _, sample = self.request(
            "POST", "/ask", {"q": "Bharat ki rajdhani kya hai?"}, cookie=cookie_b)
        self.assertIn("दिल्ली", sample)

    def test_document_size_and_count_caps(self):
        cookie = self._register("caps@example.com")
        status, _, _, text = self.request(
            "POST", "/add",
            {"title": "big", "text": "x" * (app.MAX_DOC_CHARS + 1)}, cookie=cookie)
        self.assertEqual(status, 413)
        self.assertIn("too large", text)
        old = app.MAX_DOCS_PER_USER
        app.MAX_DOCS_PER_USER = 1
        try:
            status, _, _, _ = self.request(
                "POST", "/add", {"title": "एक", "text": "पहला दस्तावेज़ है।"},
                cookie=cookie)
            self.assertEqual(status, 200)
            status, _, _, text = self.request(
                "POST", "/add", {"title": "दो", "text": "दूसरा दस्तावेज़ है।"},
                cookie=cookie)
            self.assertEqual(status, 400)
            self.assertIn("limit reached", text)
        finally:
            app.MAX_DOCS_PER_USER = old

    def test_body_cap_and_bad_content_length(self):
        old = app.MAX_BODY_BYTES
        app.MAX_BODY_BYTES = 64
        try:
            status, _, _, _ = self.request(
                "POST", "/login", {"email": "a@example.com", "password": "x" * 200})
            self.assertEqual(status, 413)
        finally:
            app.MAX_BODY_BYTES = old
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest("POST", "/login")
        conn.putheader("Content-Length", "not-a-number")
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertEqual(resp.status, 400)

    def test_short_password_rejected(self):
        status, _, _, text = self.request(
            "POST", "/register",
            {"name": "Asha", "email": "shortpw@example.com", "password": "1234567"})
        self.assertEqual(status, 400)
        self.assertIn("8", text)

    def test_cookie_secure_only_when_https(self):
        self._register("cookie@example.com")
        _, _, cookie, _ = self.request(
            "POST", "/login",
            {"email": "cookie@example.com", "password": "secret123"})
        self.assertNotIn("Secure", cookie)
        self.assertIn("HttpOnly", cookie)
        _, _, cookie, _ = self.request(
            "POST", "/login",
            {"email": "cookie@example.com", "password": "secret123"},
            headers={"X-Forwarded-Proto": "https"})
        self.assertIn("; Secure", cookie)

    def test_login_rate_limited(self):
        self._register("ratelimit@example.com")
        for _ in range(app.LOGIN_MAX_FAILURES):
            status, _, _, _ = self.request(
                "POST", "/login",
                {"email": "ratelimit@example.com", "password": "wrong-password"})
            self.assertEqual(status, 401)
        # Even the correct password is refused while rate-limited.
        status, _, _, text = self.request(
            "POST", "/login",
            {"email": "ratelimit@example.com", "password": "secret123"})
        self.assertEqual(status, 429)
        self.assertIn("Too many failed login attempts", text)

    def test_handler_error_returns_500_not_traceback(self):
        cookie = self._register("boom@example.com")
        original = app.ENGINE.answer
        def explode(*args, **kwargs):
            raise RuntimeError("kaboom-secret-detail")
        app.ENGINE.answer = explode
        try:
            status, _, _, text = self.request(
                "POST", "/ask", {"q": "rajdhani?"}, cookie=cookie)
        finally:
            app.ENGINE.answer = original
        self.assertEqual(status, 500)
        self.assertNotIn("kaboom-secret-detail", text)
        self.assertNotIn("Traceback", text)


    def test_about_requires_login_and_shows_after(self):
        status, location, _, _ = self.request("GET", "/about")
        self.assertEqual((status, location), (302, "/login"))
        status, _, cookie, _ = self.request(
            "POST", "/register",
            {"name": "Bina", "email": "about@example.com", "password": "secret123"})
        self.assertEqual(status, 302)
        status, _, _, text = self.request("GET", "/about", cookie=cookie.split(";")[0])
        self.assertEqual(status, 200)
        self.assertIn("About ScriptBridge", text)
        self.assertIn("verified citation", text)
        self.assertIn('href="/about"', text)
        self.assertNotIn("Ask a question", text)


if __name__ == "__main__":
    unittest.main()
