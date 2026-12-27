"""User accounts, sessions and search history for the web UI.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a per-user salt.
Storage: if DATABASE_URL is set (e.g. Supabase Postgres), state lives in
one JSONB row (scriptbridge_state) and survives Render restarts/redeploys.
Without it, state is a local JSON file — fine for local dev, ephemeral on
Render's free tier. The in-memory shape is the same either way.
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

ITERATIONS = 210_000
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 254
SESSION_TTL = 7 * 24 * 3600


def _hash(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS
    ).hex()


class UserStore:
    def __init__(self, path=None, database_url=None):
        self.path = path or os.environ.get(
            "SCRIPTBRIDGE_DATA",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.json"),
        )
        self.lock = threading.Lock()
        self.data = {"users": {}, "sessions": {}}
        self.storage = "json"
        self._conn = None
        url = database_url if database_url is not None else os.environ.get("DATABASE_URL")
        # An explicit path (tests, local dev) always means the JSON file.
        if url and path is None:
            self._init_postgres(url)
        elif os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    self.data.update(loaded)
            except (OSError, ValueError):
                pass

    def _init_postgres(self, url):
        import psycopg  # only needed when DATABASE_URL is set

        # Supabase requires TLS; its pooler URL may not carry sslmode.
        if "supabase" in url and "sslmode" not in url:
            url += ("&" if "?" in url else "?") + "sslmode=require"
        self._conn = psycopg.connect(url, autocommit=True)
        with self._conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS scriptbridge_state "
                "(id int PRIMARY KEY, data jsonb NOT NULL)"
            )
            cur.execute("SELECT data FROM scriptbridge_state WHERE id = 1")
            row = cur.fetchone()
        if row and isinstance(row[0], dict):
            self.data.update(row[0])
        self.storage = "postgres"

    def _save(self):
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO scriptbridge_state (id, data) VALUES (1, %s::jsonb) "
                    "ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data",
                    (json.dumps(self.data, ensure_ascii=False),),
                )
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False)
        os.replace(tmp, self.path)

    @staticmethod
    def _key(email):
        return email.strip().lower()

    def register(self, name, email, password):
        name, email = name.strip(), self._key(email)
        if (not name or len(name) > MAX_NAME_LENGTH or "@" not in email
                or len(email) > MAX_EMAIL_LENGTH
                or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH):
            return None, ("Enter your name, a valid email, and a password of "
                          f"{MIN_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} characters.")
        with self.lock:
            if email in self.data["users"]:
                return None, "An account with this email already exists. Log in instead."
            salt = secrets.token_hex(16)
            self.data["users"][email] = {
                "name": name, "email": email, "salt": salt,
                "password_hash": _hash(password, salt),
                "created_at": time.time(), "last_active": time.time(),
                "documents_added": 0, "history": [],
            }
            token = self._new_session(email)
            self._save()
            return token, None

    def login(self, email, password):
        email = self._key(email)
        with self.lock:
            user = self.data["users"].get(email)
            if not user:
                # Hash anyway so response time does not reveal whether the
                # account exists.
                _hash(password[:MAX_PASSWORD_LENGTH], "00" * 16)
                return None, "Email or password is incorrect."
            if len(password) > MAX_PASSWORD_LENGTH or not hmac.compare_digest(
                    _hash(password, user["salt"]), user["password_hash"]):
                return None, "Email or password is incorrect."
            user["last_active"] = time.time()
            token = self._new_session(email)
            self._save()
            return token, None

    def _new_session(self, email):
        token = secrets.token_urlsafe(32)
        self.data["sessions"][token] = {"email": email, "expires": time.time() + SESSION_TTL}
        return token

    def user_for_token(self, token):
        if not token:
            return None
        with self.lock:
            session = self.data["sessions"].get(token)
            if not session or session["expires"] < time.time():
                return None
            return self.data["users"].get(session["email"])

    def logout(self, token):
        with self.lock:
            if self.data["sessions"].pop(token, None) is not None:
                self._save()

    def record_search(self, email, query, confidence, abstained):
        with self.lock:
            user = self.data["users"].get(email)
            if not user:
                return
            user["history"].append({
                "query": query, "confidence": round(float(confidence), 4),
                "abstained": bool(abstained), "at": time.time(),
            })
            user["history"] = user["history"][-200:]
            user["last_active"] = time.time()
            self._save()

    def record_document(self, email):
        with self.lock:
            user = self.data["users"].get(email)
            if user:
                user["documents_added"] += 1
                user["last_active"] = time.time()
                self._save()

    @staticmethod
    def stats(user):
        history = user.get("history", [])
        answered = sum(1 for h in history if not h["abstained"])
        avg = (sum(h["confidence"] for h in history) / len(history)) if history else 0.0
        return {
            "total_searches": len(history),
            "answered": answered,
            "abstained": len(history) - answered,
            "avg_confidence": avg,
            "documents_added": user.get("documents_added", 0),
            "last_active": user.get("last_active"),
            "recent": list(reversed(history[-8:])),
        }
