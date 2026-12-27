"""ScriptBridge web UI. Standard library only; reads PORT for Render."""
import html
import os
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from scriptbridge.accounts import UserStore
from scriptbridge.cli import build_demo

ENGINE = build_demo()
STORE = UserStore()
LOCK = threading.Lock()
_counter = [0]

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

{dashboard}
<section>
<h2>Ask a question</h2>
<form method="post" action="/ask"><div class="ask-row">
<input id="q" name="q" value="{q}" placeholder="Bharat ki rajdhani kya hai?" required autofocus>
<button type="submit">Ask</button></div></form>
<div class="chips">
<form method="post" action="/ask"><button name="q" value="Bharat ki rajdhani kya hai?">Bharat ki rajdhani kya hai?</button></form>
<form method="post" action="/ask"><button name="q" value="गंगा नदी के बारे में बताओ">गंगा नदी के बारे में बताओ</button></form>
<form method="post" action="/ask"><button name="q" value="Chandrayaan landing kab hui thi?">Chandrayaan landing kab hui thi?</button></form>
<form method="post" action="/ask"><button name="q" value="samvidhan kab lagu hua?">samvidhan kab lagu hua?</button></form>
<form method="post" action="/ask"><button name="q" value="Bitcoin ka price kya hai?">Bitcoin ka price kya hai?</button></form>
</div>
</section>
{result}
<section>
<h2>Add your own document</h2>
<form method="post" action="/add"><div class="grid">
<div><label for="title">Title</label>
<input id="title" name="title" placeholder="दस्तावेज़ का शीर्षक" required></div>
<div><label for="text">Text</label>
<textarea id="text" name="text" placeholder="यहाँ हिंदी पाठ लिखें…" required></textarea></div>
<div><button type="submit">Add document</button></div>
</div></form>
<p class="meta">{doc_count} chunks indexed right now. Documents you add stay in memory for this session.</p>
</section>
</main>
<footer>Phonetic BM25 + TF-IDF retrieval with logistic fusion, evaluated on 1,190 XQuAD Hindi
questions — 89.3% Recall@1 for noisy Hinglish queries, against 25.3% for dense retrieval alone.</footer>
</body></html>"""


def nav_html(user):
    if user:
        return (f'<div class="nav"><span class="who">{html.escape(user["name"])}</span>'
                '<a href="/#dashboard">Dashboard</a>'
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
    body = f"""<section class="auth"><h2>{title}</h2>{err}
<form method="post" action="/{mode}"><div class="grid">{name_field}
<div><label for="email">Email</label>
<input id="email" name="email" type="email" required{'' if is_register else ' autofocus'}></div>
<div><label for="password">Password</label>
<input id="password" name="password" type="password" required minlength="6"></div>
<div><button type="submit">{'Register' if is_register else 'Log in'}</button></div>
</div></form><p class="alt">{alt}</p></section>"""
    # Standalone auth page: guests must not see the ask/add/dashboard UI at all.
    head = PAGE.split("<main>")[0].format(nav="")
    return (head + "<main>"
            '<h1>Ask in Hinglish.<br>Get answers from Hindi text.</h1>'
            '<p class="lede">Log in to ask questions, add documents, and see your search history.</p>'
            + body + "</main></body></html>")



def render(q="", result_html="", user=None):
    with LOCK:
        count = len(ENGINE.chunks)
    return PAGE.format(q=html.escape(q, quote=True), result=result_html, doc_count=count,
                       nav=nav_html(user), dashboard=dashboard_html(user))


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
    def _send(self, body, status=200, cookie=None, location=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)

    def _token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("session")
        return morsel.value if morsel else None

    def _user(self):
        return STORE.user_for_token(self._token())

    @staticmethod
    def _cookie(token):
        return f"session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={7 * 24 * 3600}"

    def do_GET(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        user = self._user()
        if path in ("/login", "/register"):
            if user:
                return self._send("", 302, location="/")
            return self._send(auth_page(path[1:]))
        if not user:
            return self._send("", 302, location="/login")
        if path not in ("/", "/index.html"):
            return self.send_error(404)
        self._send(render(user=user))

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        field = lambda name: form.get(name, [""])[0].strip()
        if self.path == "/register":
            token, error = STORE.register(field("name"), field("email"), field("password"))
            if error:
                return self._send(auth_page("register", error), 400)
            return self._send("", 302, cookie=self._cookie(token), location="/")
        if self.path == "/login":
            token, error = STORE.login(field("email"), field("password"))
            if error:
                return self._send(auth_page("login", error), 401)
            return self._send("", 302, cookie=self._cookie(token), location="/")
        if self.path == "/logout":
            STORE.logout(self._token())
            return self._send("", 302, cookie="session=; Path=/; HttpOnly; Max-Age=0", location="/login")
        user = self._user()
        if self.path in ("/ask", "/add") and not user:
            return self._send("", 302, location="/login")
        if self.path == "/ask":
            q = field("q")
            with LOCK:
                result = ENGINE.answer(q) if q else None
            if result:
                STORE.record_search(user["email"], q, result["confidence"], result["abstained"])
            self._send(render(q, result_html(result) if result else "", user=self._user()))
        elif self.path == "/add":
            title, text = field("title"), field("text")
            note = ""
            if title and text:
                with LOCK:
                    _counter[0] += 1
                    ENGINE.add_document(f"user{_counter[0]}", title, text)
                STORE.record_document(user["email"])
                note = ('<section><h2>Document added</h2>'
                        '<p class="answer" style="font-size:18px">Indexed and ready.</p>'
                        '<p class="meta">Ask a question about it above — in Hinglish, '
                        "Devanagari, or English.</p></section>")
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
