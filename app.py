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
<title>ScriptBridge RAG</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f7f7f5;color:#1a1a1a}}
main{{max-width:760px;margin:0 auto;padding:32px 20px 64px}}
h1{{font-size:28px;margin:0 0 6px}} .sub{{color:#555;margin:0 0 24px;line-height:1.5}}
.card{{background:#fff;border:1px solid #e3e3de;border-radius:12px;padding:20px;margin-bottom:16px}}
label{{display:block;font-weight:600;margin-bottom:8px}}
input,textarea{{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #ccc;border-radius:8px;font:inherit}}
textarea{{min-height:90px;resize:vertical}}
button{{margin-top:12px;background:#1a1a1a;color:#fff;border:0;padding:10px 18px;border-radius:8px;font:inherit;cursor:pointer}}
.chips button{{background:#eee;color:#1a1a1a;margin:4px 6px 0 0;padding:6px 12px;font-size:14px}}
.answer{{font-size:18px;line-height:1.6}} .meta{{color:#555;font-size:14px;margin-top:10px;line-height:1.7}}
table{{width:100%;border-collapse:collapse;font-size:14px;margin-top:8px}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #eee}}
.badge{{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12px;font-weight:600}}
.ok{{background:#e2f2e4;color:#14632a}} .no{{background:#fde8e8;color:#8a1f1f}}
</style></head><body><main>
<h1>ScriptBridge RAG</h1>
<p class="sub">Ask in Roman Hinglish, Devanagari, or English over Hindi documents.
Answers are exact sentences with a verified citation — or the system abstains.</p>

<div class="card">
<form method="post" action="/ask">
<label for="q">Your question</label>
<input id="q" name="q" value="{q}" placeholder="Bharat ki rajdhani kya hai?" required>
<button type="submit">Ask</button>
</form>
<div class="chips">
<form method="post" action="/ask" style="display:inline"><button name="q" value="Bharat ki rajdhani kya hai?">Bharat ki rajdhani kya hai?</button></form>
<form method="post" action="/ask" style="display:inline"><button name="q" value="गंगा नदी के बारे में बताओ">गंगा नदी के बारे में बताओ</button></form>
<form method="post" action="/ask" style="display:inline"><button name="q" value="Chandrayaan landing kab hui thi?">Chandrayaan landing kab hui thi?</button></form>
<form method="post" action="/ask" style="display:inline"><button name="q" value="Bitcoin ka price kya hai?">Bitcoin ka price kya hai?</button></form>
</div>
</div>
{result}
<div class="card">
<form method="post" action="/add">
<label for="title">Add a document — title</label>
<input id="title" name="title" placeholder="दस्तावेज़ का शीर्षक" required>
<label for="text" style="margin-top:14px">Text (Hindi / Devanagari works best)</label>
<textarea id="text" name="text" placeholder="यहाँ हिंदी पाठ लिखें…" required></textarea>
<button type="submit">Add document</button>
</form>
<p class="meta">{doc_count} chunks indexed. Added documents live in memory for this session.</p>
</div>
</main></body></html>"""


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
    table = ("<table><tr><th>Rank</th><th>Chunk</th><th>Phonetic BM25</th>"
             "<th>TF-IDF cosine</th><th>Fusion</th></tr>" + rows + "</table>") if rows else ""
    if result["abstained"]:
        body = ('<p class="answer">जानकारी उपलब्ध नहीं है। '
                '<span class="badge no">abstained</span></p>'
                f'<p class="meta">Confidence {result["confidence"]:.0%} is below the '
                "45% floor, so no answer is shown instead of guessing.</p>")
    else:
        cite = result["citation"]
        body = (f'<p class="answer">{html.escape(result["answer"])}</p>'
                f'<p class="meta"><span class="badge ok">citation verified</span> '
                f'{html.escape(cite["title"])} · {html.escape(cite["chunk_id"])} · '
                f'confidence {result["confidence"]:.0%}</p>')
    return f'<div class="card">{body}{table}</div>'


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
                note = ('<div class="card"><p class="answer">Document added.</p>'
                        '<p class="meta">Now ask a question about it above.</p></div>')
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
