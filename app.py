"""ScriptBridge web UI. Standard library only; reads PORT for Render."""
import html
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from scriptbridge.cli import build_demo

ENGINE = build_demo()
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
@media(max-width:640px){{h1{{font-size:27px}}.ask-row{{flex-direction:column}}section{{padding:20px}}main{{padding:28px 16px 56px}}}}
</style></head><body>
<header><div class="bar"><div class="logo">Script<span>Bridge</span></div>
<div class="tag">Hinglish questions · Hindi documents · verified citations</div></div></header>
<main>
<h1>Ask in Hinglish.<br>Get answers from Hindi text.</h1>
<p class="lede">Type in Roman Hinglish, Devanagari, or English. Every answer is an exact
sentence from a document, shown with its source — and when confidence is low,
ScriptBridge says so instead of guessing.</p>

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


def render(q="", result_html=""):
    with LOCK:
        count = len(ENGINE.chunks)
    return PAGE.format(q=html.escape(q, quote=True), result=result_html, doc_count=count)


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
    def _send(self, body):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(render())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        if self.path == "/ask":
            q = form.get("q", [""])[0].strip()
            with LOCK:
                result = ENGINE.answer(q) if q else None
            self._send(render(q, result_html(result) if result else ""))
        elif self.path == "/add":
            title = form.get("title", [""])[0].strip()
            text = form.get("text", [""])[0].strip()
            note = ""
            if title and text:
                with LOCK:
                    _counter[0] += 1
                    ENGINE.add_document(f"user{_counter[0]}", title, text)
                note = ('<section><h2>Document added</h2>'
                        '<p class="answer" style="font-size:18px">Indexed and ready.</p>'
                        '<p class="meta">Ask a question about it above — in Hinglish, '
                        "Devanagari, or English.</p></section>")
            self._send(render("", note))
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def main():
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
