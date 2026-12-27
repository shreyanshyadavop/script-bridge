"""ScriptBridge web UI. Standard library only; reads PORT for Render."""
import html
import os
import secrets
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from scriptbridge.accounts import UserStore
from scriptbridge.cli import build_demo

ENGINE = build_demo()  # shared sample corpus (owner=None)
STORE = UserStore()
LOCK = threading.RLock()  # render() re-enters via add_html()

# Abuse / resource caps. The body cap must fit a max-size Devanagari document
# after form percent-encoding (~9 bytes per character), hence 512 KiB.
MAX_BODY_BYTES = 512 * 1024
MAX_DOC_CHARS = 20_000
MAX_DOCS_PER_USER = 20
MAX_TITLE_CHARS = 200
MAX_QUERY_CHARS = 500
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300
_login_failures = {}  # (client_ip, email) -> [failure timestamps]
_login_lock = threading.Lock()

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ScriptBridge — Hinglish RAG</title>
<style>
:root{{--ink:#17202a;--muted:#5b6b7a;--line:#e4e8ec;--accent:#0f766e;--accent-soft:#e6f4f1;--bg:#fbfcfc}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}}
header{{border-bottom:1px solid var(--line);background:#fff}}
.bar{{max-width:880px;margin:0 auto;padding:18px 24px;display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}}
.logo{{font-size:20px;font-weight:750;letter-spacing:-.02em}}
.logo span{{color:var(--accent)}}
.tag{{color:var(--muted);font-size:13.5px}}
main{{max-width:880px;margin:0 auto;padding:40px 24px 72px}}
h1{{font-size:34px;line-height:1.15;letter-spacing:-.03em;margin:0 0 10px;font-weight:750}}
.lede{{color:var(--muted);font-size:16.5px;line-height:1.65;margin:0 0 32px;max-width:640px}}
section{{background:#fff;border:1px solid var(--line);border-radius:16px;padding:26px;margin-bottom:20px}}
h2{{font-size:13px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);margin:0 0 16px;font-weight:700}}
label{{display:block;font-weight:600;font-size:14.5px;margin:0 0 8px}}
input,textarea{{width:100%;padding:13px 15px;border:1.5px solid var(--line);border-radius:10px;
font:inherit;font-size:16px;background:#fff;color:var(--ink)}}
textarea{{min-height:110px;resize:vertical;line-height:1.6}}
input:focus,textarea:focus{{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}}
.ask-row{{display:flex;gap:10px}}
.ask-row input{{flex:1}}
button{{background:var(--accent);color:#fff;border:0;padding:13px 24px;border-radius:10px;
font:inherit;font-weight:650;font-size:15px;cursor:pointer;white-space:nowrap}}
button:hover{{background:#0b5f58}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}}
.chips form{{margin:0}}
.chips button{{background:#fff;color:var(--ink);border:1px solid var(--line);
padding:8px 14px;border-radius:99px;font-size:13.5px;font-weight:550}}
.chips button:hover{{border-color:var(--accent);color:var(--accent)}}
.answer{{font-size:21px;line-height:1.6;margin:0 0 18px;font-weight:560}}
.cite{{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:14px 16px;
background:var(--accent-soft);border-radius:10px;font-size:14px}}
.cite .src{{font-weight:650}}
.badge{{display:inline-block;padding:3px 10px;border-radius:99px;font-size:12px;font-weight:700}}
.ok{{background:var(--accent);color:#fff}} .no{{background:#fde8e8;color:#8a1f1f}}
.conf{{margin-left:auto;color:var(--muted);font-size:13.5px}}
.meter{{height:6px;background:var(--line);border-radius:99px;margin-top:14px;overflow:hidden}}
.meter i{{display:block;height:100%;background:var(--accent);border-radius:99px}}
.meta{{color:var(--muted);font-size:14px;line-height:1.7;margin:12px 0 0}}
details{{margin-top:20px;border-top:1px solid var(--line);padding-top:16px}}
summary{{cursor:pointer;font-size:14px;font-weight:600;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:12px}}
th{{text-align:left;color:var(--muted);font-weight:600;padding:8px 10px;border-bottom:1.5px solid var(--line)}}
td{{padding:9px 10px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}}
tr:last-child td{{border-bottom:0}}
.grid{{display:grid;grid-template-columns:1fr;gap:16px}}
footer{{max-width:880px;margin:0 auto;padding:0 24px 40px;color:var(--muted);font-size:13.5px;line-height:1.7}}
.nav{{margin-left:auto;display:flex;align-items:center;gap:14px;font-size:14px}}
.nav a{{color:var(--accent);text-decoration:none;font-weight:650}}
.nav form{{margin:0}} .nav button{{padding:8px 16px;font-size:13.5px}}
.who{{color:var(--muted)}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:14px;margin-bottom:18px}}
.stat{{border:1px solid var(--line);border-radius:12px;padding:16px}}
.stat b{{display:block;font-size:26px;letter-spacing:-.02em}}
.stat span{{color:var(--muted);font-size:12.5px;text-transform:uppercase;letter-spacing:.06em}}
.error{{background:#fde8e8;color:#8a1f1f;padding:12px 16px;border-radius:10px;margin-bottom:16px;font-size:14.5px}}
.auth{{max-width:440px;margin:0 auto}}
.about p{{color:var(--muted);font-size:16px;line-height:1.75;margin:0 0 16px}}
.about p:last-child{{margin-bottom:0}}
.about b{{color:var(--ink)}}
.points{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:6px}}
.point{{border:1px solid var(--line);border-radius:12px;padding:18px}}
.point h3{{margin:0 0 8px;font-size:16px;letter-spacing:-.01em}}
.point p{{margin:0;font-size:14.5px}}
@media(max-width:640px){{.points{{grid-template-columns:1fr}}}}
.cta{{display:inline-block;background:var(--accent);color:#fff;padding:13px 24px;border-radius:10px;font-weight:650;font-size:15px;text-decoration:none;margin-right:10px}}
.cta.secondary{{background:#fff;color:var(--accent);border:1.5px solid var(--accent)}}
.alt{{color:var(--muted);font-size:14px;margin-top:16px}} .alt a{{color:var(--accent);font-weight:650;text-decoration:none}}
@media(max-width:640px){{h1{{font-size:27px}}.ask-row{{flex-direction:column}}section{{padding:20px}}main{{padding:28px 16px 56px}}}}
</style></head><body>
<header><div class="bar"><div class="logo">Script<span>Bridge</span></div>
<div class="tag">Hinglish questions · Hindi documents · verified citations</div>{nav}</div></header>
<main>
<h1>Ask in Hinglish.<br>Get answers from Hindi text.</h1>
<p class="lede">Type in Roman Hinglish, Devanagari, or English. Every answer is an exact
sentence from a document, shown with its source — and when confidence is low,
ScriptBridge says so instead of guessing.</p>

{content}
</main>
<footer>Phonetic BM25 + phonetic TF-IDF retrieval with hand-set fusion weights (not the trained
research gate). The underlying approach was evaluated on 1,190 XQuAD Hindi questions — 89.3%
Recall@1 for noisy Hinglish queries, against 25.3% for dense retrieval alone.</footer>
</body></html>"""


def nav_html(user):
    if user:
        return (f'<div class="nav"><span class="who">{html.escape(user["name"])}</span>'
                '<a href="/#dashboard">Dashboard</a><a href="/about">About</a>'
                '<form method="post" action="/logout"><button type="submit">Log out</button></form></div>')
    return '<div class="nav"><a href="/login">Log in</a><a href="/register">Register</a></div>'


def dashboard_html(user):
    if not user:
        return ""
    st = UserStore.stats(user)
    last = time.strftime("%d %b %Y, %I:%M %p", time.localtime(st["last_active"])) if st["last_active"] else "—"
    cards = "".join(
        f'<div class="stat"><b>{value}</b><span>{label}</span></div>'
        for value, label in [
            (st["total_searches"], "Total searches"),
            (st["answered"], "Answered"),
            (st["abstained"], "Abstained"),
            (f'{st["avg_confidence"]:.0%}', "Avg confidence"),
            (st["documents_added"], "Documents added"),
        ])
    if st["recent"]:
        rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{:.0%}</td><td>{}</td></tr>".format(
                html.escape(h["query"]),
                time.strftime("%d %b, %I:%M %p", time.localtime(h["at"])),
                h["confidence"],
                '<span class="badge no">abstained</span>' if h["abstained"]
                else '<span class="badge ok">answered</span>')
            for h in st["recent"])
        recent = ("<table><tr><th>Search</th><th>When</th><th>Confidence</th><th>Result</th></tr>"
                  + rows + "</table>")
    else:
        recent = '<p class="meta">No searches yet. Ask your first question below.</p>'
    return (f'<section id="dashboard"><h2>Your dashboard</h2><div class="stats">{cards}</div>'
            f'<p class="meta">Last active: {last}</p>'
            f'<h2 style="margin-top:22px">Recent searches</h2>{recent}</section>')


def auth_page(mode, error=""):
    is_register = mode == "register"
    title = "Create your account" if is_register else "Welcome back"
    name_field = ('<div><label for="name">Name</label>'
                  '<input id="name" name="name" required autofocus></div>') if is_register else ""
    err = f'<div class="error">{html.escape(error)}</div>' if error else ""
    alt = ('Already have an account? <a href="/login">Log in</a>' if is_register
           else 'New here? <a href="/register">Create an account</a>')
    hint = '<p class="meta">Use at least 8 characters.</p>' if is_register else ""
    body = f"""<section class="auth"><h2>{title}</h2>{err}
<form method="post" action="/{mode}"><div class="grid">{name_field}
<div><label for="email">Email</label>
<input id="email" name="email" type="email" required{'' if is_register else ' autofocus'}></div>
<div><label for="password">Password</label>
<input id="password" name="password" type="password" required minlength="8" maxlength="128"></div>
<div><button type="submit">{'Register' if is_register else 'Log in'}</button></div>
</div></form>{hint}<p class="alt">{alt}</p></section>"""
    # Standalone auth page: guests must not see the ask/add/dashboard UI at all.
    head = PAGE.split("<main>")[0].format(nav=nav_html(None))
    return (head + "<main>"
            '<h1>Ask in Hinglish.<br>Get answers from Hindi text.</h1>'
            '<p class="lede">Log in to ask questions, add documents, and see your search history.</p>'
            + body + "</main></body></html>")



def about_page(user):
    head = PAGE.split("<main>")[0].format(nav=nav_html(user))
    return (head + """<main>
<h1>About ScriptBridge</h1>
<p class="lede">Most of us type the way we talk — "Bharat ki rajdhani kya hai?" —
but the information we need often sits in Hindi text written in Devanagari.
ScriptBridge connects the two.</p>

<section class="about">
<h2>What it does</h2>
<p>You ask a question in <b>Roman Hinglish, Devanagari, or English</b>.
ScriptBridge looks through Hindi documents and answers with an
<b>exact sentence from the document</b>, shown with its source, so you can
check where the answer came from. You can also add your own Hindi documents
and ask questions about them.</p>
</section>

<section class="about">
<h2>What is different</h2>
<div class="points">
<div class="point"><h3>Hinglish is welcome</h3>
<p>Spelling can vary — <i>samvidhan</i> or <i>sanvidhan</i>, <i>chhutti</i> or
<i>chutti</i>. The search understands that these are the same word being typed
the way it sounds.</p></div>
<div class="point"><h3>Answers you can verify</h3>
<p>Every answer is copied word for word from a document and carries a
<b>verified citation</b>. Nothing is written up or made up.</p></div>
<div class="point"><h3>It says "I don't know"</h3>
<p>When the documents do not contain a confident answer, ScriptBridge
<b>abstains</b> instead of guessing — a wrong answer is worse than no answer.</p></div>
<div class="point"><h3>Your searches stay yours</h3>
<p>Your dashboard keeps your recent searches and simple stats, so you can see
what you asked and how it went.</p></div>
</div>
</section>

<section class="about">
<h2>Try it</h2>
<p>Ask about the capital, the Ganga, Chandrayaan, or the Constitution — in
whichever script feels natural. Then try a question the documents cannot
answer, and watch it honestly say so.</p>
</section>
</main></body></html>""")


def guest_html():
    """Landing for guests: explains login is required. Deliberately contains
    no ask/add form and no login/register form — auth lives on its own pages."""
    return """<section>
<h2>Login required</h2>
<p class="answer" style="font-size:19px">Log in to ask questions.</p>
<p class="meta">Asking questions, adding your own documents, and your search
dashboard are available after login. Your documents are private: only you can
search them, alongside the shared sample documents.</p>
<p style="margin-top:20px"><a class="cta" href="/login">Log in</a><a class="cta secondary" href="/register">Create an account</a></p>
</section>"""


def ask_html(q):
    return f"""<section>
<h2>Ask a question</h2>
<form method="post" action="/ask"><div class="ask-row">
<input id="q" name="q" value="{html.escape(q, quote=True)}" maxlength="{MAX_QUERY_CHARS}" placeholder="Bharat ki rajdhani kya hai?" required autofocus>
<button type="submit">Ask</button></div></form>
<div class="chips">
<form method="post" action="/ask"><button name="q" value="Bharat ki rajdhani kya hai?">Bharat ki rajdhani kya hai?</button></form>
<form method="post" action="/ask"><button name="q" value="गंगा नदी के बारे में बताओ">गंगा नदी के बारे में बताओ</button></form>
<form method="post" action="/ask"><button name="q" value="Chandrayaan landing kab hui thi?">Chandrayaan landing kab hui thi?</button></form>
<form method="post" action="/ask"><button name="q" value="samvidhan kab lagu hua?">samvidhan kab lagu hua?</button></form>
<form method="post" action="/ask"><button name="q" value="Bitcoin ka price kya hai?">Bitcoin ka price kya hai?</button></form>
</div>
</section>"""


def add_html(user):
    with LOCK:
        count = ENGINE.visible_chunk_count(user["email"])
        own = ENGINE.document_count(user["email"])
    return f"""<section>
<h2>Add your own document</h2>
<form method="post" action="/add"><div class="grid">
<div><label for="title">Title</label>
<input id="title" name="title" maxlength="{MAX_TITLE_CHARS}" placeholder="दस्तावेज़ का शीर्षक" required></div>
<div><label for="text">Text</label>
<textarea id="text" name="text" maxlength="{MAX_DOC_CHARS}" placeholder="यहाँ हिंदी पाठ लिखें…" required></textarea></div>
<div><button type="submit">Add document</button></div>
</div></form>
<p class="meta">{count} chunks are searchable by you right now (shared sample documents
plus your own). Your documents are private — only your account can search them.
Limit: {MAX_DOCS_PER_USER} documents of up to {MAX_DOC_CHARS:,} characters each
({own} added so far). Documents stay in memory and reset when the server restarts.</p>
</section>"""


def notice_html(message):
    return f'<section><div class="error" style="margin:0">{html.escape(message)}</div></section>'


def render(q="", result_html="", user=None, notice=""):
    if user:
        content = (dashboard_html(user) + ask_html(q)
                   + (notice_html(notice) if notice else "")
                   + result_html + add_html(user))
    else:
        content = guest_html()
    return PAGE.format(nav=nav_html(user), content=content)


def result_html(result):
    rows = "".join(
        "<tr><td>#{}</td><td>{}</td><td>{:.2f}</td><td>{:.2f}</td><td>{:.0%}</td></tr>".format(
            i, html.escape(item["chunk"].chunk_id), item["bm25"],
            item["cosine"], item["confidence"])
        for i, item in enumerate(result["ranked"], 1))
    details = ("<details><summary>How this was retrieved</summary>"
               "<table><tr><th>Rank</th><th>Chunk</th><th>Phonetic BM25</th>"
               "<th>TF-IDF cosine</th><th>Fusion</th></tr>" + rows + "</table></details>") if rows else ""
    pct = round(result["confidence"] * 100)
    meter = f'<div class="meter"><i style="width:{pct}%"></i></div>'
    if result["abstained"]:
        body = ('<h2>Answer</h2><p class="answer">जानकारी उपलब्ध नहीं है।</p>'
                f'<div class="cite"><span class="badge no">abstained</span>'
                f'<span>Not enough evidence in the documents.</span>'
                f'<span class="conf">confidence {pct}% · floor 45%</span></div>{meter}'
                '<p class="meta">Below the confidence floor, ScriptBridge refuses to answer '
                "rather than invent one. Try rephrasing, or add a document that covers it.</p>")
    else:
        cite = result["citation"]
        body = (f'<h2>Answer</h2><p class="answer">{html.escape(result["answer"])}</p>'
                f'<div class="cite"><span class="badge ok">citation verified</span>'
                f'<span class="src">{html.escape(cite["title"])}</span>'
                f'<span>{html.escape(cite["chunk_id"])}</span>'
                f'<span class="conf">confidence {pct}%</span></div>{meter}')
    return f"<section>{body}{details}</section>"


class Handler(BaseHTTPRequestHandler):
    # -- plumbing ---------------------------------------------------------
    def _send(self, body, status=200, cookie=None, location=None):
        data = body.encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            if location:
                self.send_header("Location", location)
            self.end_headers()
            if data:
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("session")
        return morsel.value if morsel else None

    def _user(self):
        return STORE.user_for_token(self._token())

    def _is_https(self):
        # Render terminates TLS and forwards the original scheme.
        proto = self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
        return proto == "https"

    def _cookie(self, token):
        secure = "; Secure" if self._is_https() else ""
        return (f"session={token}; Path=/; HttpOnly; SameSite=Lax{secure}; "
                f"Max-Age={7 * 24 * 3600}")

    def _clear_cookie(self):
        secure = "; Secure" if self._is_https() else ""
        return f"session=; Path=/; HttpOnly; SameSite=Lax{secure}; Max-Age=0"

    # -- login rate limiting ----------------------------------------------
    def _login_key(self, email):
        return (self.client_address[0], email.strip().lower())

    def _login_blocked(self, email):
        cutoff = time.time() - LOGIN_WINDOW_SECONDS
        with _login_lock:
            hits = [t for t in _login_failures.get(self._login_key(email), []) if t > cutoff]
            _login_failures[self._login_key(email)] = hits
            return len(hits) >= LOGIN_MAX_FAILURES

    def _record_login_failure(self, email):
        with _login_lock:
            _login_failures.setdefault(self._login_key(email), []).append(time.time())

    def _clear_login_failures(self, email):
        with _login_lock:
            _login_failures.pop(self._login_key(email), None)

    # -- request handling ---------------------------------------------------
    def do_GET(self):
        try:
            self._get()
        except Exception:
            self._fail()

    def do_POST(self):
        try:
            self._post()
        except Exception:
            self._fail()

    def _fail(self):
        # Never leak a traceback or drop the connection on a handler bug.
        print("handler error:", sys.exc_info()[1], file=sys.stderr)
        try:
            self._send("<h1>Something went wrong</h1><p>Please try again.</p>", 500)
        except Exception:
            pass

    def _get(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        user = self._user()
        if path in ("/login", "/register"):
            if user:
                return self._send("", 302, location="/")
            return self._send(auth_page(path[1:]))
        if path == "/about":
            if not user:
                return self._send("", 302, location="/login")
            return self._send(about_page(user))
        if path in ("/", "/index.html"):
            # Guests get the login-required landing (no usable ask form);
            # logged-in users get dashboard + ask + add.
            return self._send(render(user=user))
        return self.send_error(404)

    def _read_form(self):
        """Return parsed form dict, or None after sending an error response."""
        raw = self.headers.get("Content-Length")
        try:
            length = int(raw) if raw is not None else 0
        except ValueError:
            self._send("<h1>Bad request</h1>", 400)
            return None
        if length < 0:
            self._send("<h1>Bad request</h1>", 400)
            return None
        if length > MAX_BODY_BYTES:
            self._send("<h1>Request too large</h1>", 413)
            return None
        try:
            return parse_qs(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._send("<h1>Bad request</h1>", 400)
            return None

    def _post(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        form = self._read_form()
        if form is None:
            return
        field = lambda name: form.get(name, [""])[0].strip()
        if path == "/register":
            token, error = STORE.register(field("name"), field("email"), field("password"))
            if error:
                return self._send(auth_page("register", error), 400)
            return self._send("", 302, cookie=self._cookie(token), location="/")
        if path == "/login":
            email = field("email")
            if self._login_blocked(email):
                return self._send(auth_page(
                    "login", "Too many failed login attempts. Wait a few minutes and try again."), 429)
            token, error = STORE.login(email, field("password"))
            if error:
                self._record_login_failure(email)
                return self._send(auth_page("login", error), 401)
            self._clear_login_failures(email)
            return self._send("", 302, cookie=self._cookie(token), location="/")
        if path == "/logout":
            STORE.logout(self._token())
            return self._send("", 302, cookie=self._clear_cookie(), location="/login")
        user = self._user()
        if path in ("/ask", "/add") and not user:
            return self._send("", 302, location="/login")
        if path == "/ask":
            q = field("q")
            if len(q) > MAX_QUERY_CHARS:
                return self._send(render(user=user, notice="Question is too long."), 400)
            result = None
            if q:
                with LOCK:
                    # Only the shared sample corpus + this user's own docs.
                    result = ENGINE.answer(q, owner=user["email"])
                STORE.record_search(user["email"], q, result["confidence"], result["abstained"])
            self._send(render(q, result_html(result) if result else "", user=self._user()))
        elif path == "/add":
            title, text = field("title"), field("text")
            if not title or not text:
                return self._send(render(user=user, notice="Add a title and some text."), 400)
            if len(title) > MAX_TITLE_CHARS or len(text) > MAX_DOC_CHARS:
                return self._send(render(user=user, notice=(
                    f"Document too large: title up to {MAX_TITLE_CHARS} and text up to "
                    f"{MAX_DOC_CHARS:,} characters.")), 413)
            with LOCK:
                if ENGINE.document_count(user["email"]) >= MAX_DOCS_PER_USER:
                    return self._send(render(user=user, notice=(
                        f"Document limit reached ({MAX_DOCS_PER_USER} per account).")), 400)
                ENGINE.add_document(f"user-{secrets.token_hex(6)}", title, text,
                                    owner=user["email"])
            STORE.record_document(user["email"])
            note = ('<section><h2>Document added</h2>'
                    '<p class="answer" style="font-size:18px">Indexed and ready.</p>'
                    '<p class="meta">It is private to your account. Ask a question about '
                    "it above — in Hinglish, Devanagari, or English.</p></section>")
            self._send(render("", note, user=self._user()))
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def main():
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
