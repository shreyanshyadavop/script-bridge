# ScriptBridge RAG

Ask questions in Roman Hinglish over Devanagari Hindi documents. Answers come with a verified citation, or the system abstains.

Most RAG systems break when the user types Hindi in Roman script
("Bharat ki rajdhani kya hai?") against Devanagari documents. Dense
embeddings lose most of the signal across scripts. ScriptBridge fixes the
retrieval layer instead of hoping the embedding model will.

## How it works

1. **Transliteration** — Devanagari documents are converted to Roman with a
   deterministic, dependency-free transliterator.
2. **Phonetic normalization** — spelling variants Hinglish typists produce
   interchangeably are collapsed to one form: `aa→a`, `ee→i`, `oo→u`,
   `ph→f`, `v↔w`, `z→j`, doubled letters, medial/final schwa deletion.
   `chhutti`, `chutti` and `chuti` become the same token.
3. **Hybrid retrieval** — phonetic BM25 (lexical) + TF-IDF cosine
   (dense-style) over plain tokens.
4. **Logistic-style fusion** — a gate that lets the phonetic channel
   dominate for Roman queries, mirroring the research finding below.
5. **Citation-verified answer** — the answer is an exact sentence from the
   top chunk, checked verbatim against the source before it is shown,
   with document/chunk citation.
6. **Abstention** — below 45% confidence the system says the information
   is not available instead of hallucinating.
7. **Accounts + dashboard** — asking requires login. Passwords are stored
   as PBKDF2-HMAC-SHA256 hashes with per-user salts, sessions are
   HttpOnly cookies, and every search is recorded per user. After login
   the dashboard shows total searches, answered vs abstained, average
   confidence, documents added, last active time, and recent searches.

## Research behind it

Measured on XQuAD-Hindi (1,190 questions, 240 Devanagari contexts) with
synthetic noisy-Hinglish queries, BGE-M3 embeddings:

| Method | Recall@1 |
|---|---:|
| Dense only (noisy Hinglish query) | 25.3% |
| Phonetic BM25 | **89.3%** |
| Logistic fusion gate (test 50) | **90.0%** |
| Devanagari query baseline (dense) | 91.2% |

Six classifiers were compared as the fusion gate (Logistic Regression,
Random Forest, XGBoost, SVM, MLP, GaussianNB); plain logistic regression
was best/tied-best, so the gate stays simple.

## Run it

No dependencies — Python 3.9+ standard library only.

Web UI:

```bash
python3 app.py          # http://localhost:8000
```

CLI:

```bash
python3 main.py
# > Bharat ki rajdhani kya hai?
# > गंगा नदी के बारे में बताओ
# > Bitcoin ka price kya hai?   (abstains — not in the documents)

python3 -m unittest discover -s tests
```

## Deploy on Render

1. Render dashboard → **New → Web Service**
2. Connect the GitHub repository `script-bridge`, branch `main`
3. Runtime: **Python 3**
4. Build command: *(leave empty — no dependencies)*
5. Start command: `python app.py`
6. Instance type: **Free**, then **Create Web Service**

`render.yaml` in this repo carries the same settings, so a Blueprint
deploy also works. The app reads the `PORT` environment variable Render
provides. On the free tier the service sleeps when idle; the first
request after a while takes a few seconds to wake it.

## Use as a library

```python
from scriptbridge import ScriptBridge

engine = ScriptBridge()
engine.add_document("doc1", "भारत परिचय", "भारत की राजधानी नई दिल्ली है।")
result = engine.answer("Bharat ki rajdhani kya hai?")
print(result["answer"], result["citation"])
```

## Limitations

- The Hinglish queries in the research are synthetic (generated noise over
  transliteration), not yet validated on natural human Hinglish.
- The transliterator is simplified; conjuncts and some matras are
  approximate. It is built for retrieval matching, not publication text.
- Answers are extractive sentences, not LLM-generated prose. Every answer can be checked word for word against the source.
- The TF-IDF channel stands in for a dense embedding model so the project
  runs anywhere; swapping in BGE-M3 is the natural next step.
- Accounts, sessions and search history live in a local JSON file
  (`data.json`). On Render's free tier the filesystem is ephemeral, so
  accounts and history reset on redeploy or restart. A real deployment
  needs a database (for example Render Postgres) behind the same store
  interface.
