<div align="center">

# ScriptBridge RAG

**Ask in Roman Hinglish. Get citation-verified answers from Devanagari Hindi documents — or an honest abstention.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=for-the-badge)](https://script-bridge.onrender.com)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)
[![Postgres](https://img.shields.io/badge/Postgres-Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com)
[![Tests](https://img.shields.io/badge/tests-28%20passing-brightgreen?style=for-the-badge)](#run-it)

**Live:** https://script-bridge.onrender.com
<br><sub>Free tier — the first request after idle takes a few seconds to wake the service. Login required.</sub>

</div>

Ask questions in Roman Hinglish over Devanagari Hindi documents. Answers come with a verified citation, or the system abstains.

Most RAG systems break when the user types Hindi in Roman script
("Bharat ki rajdhani kya hai?") against Devanagari documents. Dense
embeddings lose most of the signal across scripts. ScriptBridge fixes the
retrieval layer instead of hoping the embedding model will.

## At a glance

| Area | What it does |
|---|---|
| Query scripts | Roman Hinglish, Devanagari and English over Devanagari documents |
| Retrieval | Phonetic BM25 + TF-IDF cosine over phonetic-normalized tokens |
| Fusion | Hand-set logistic-shaped score (not trained coefficients — see below) |
| Answer | Exact sentence from source, verbatim-verified, with citation |
| Abstention | Below 45% confidence it says information is not available |
| Accounts | Login-gated app, per-user history/dashboard, private documents |
| Storage | Postgres JSONB row via `DATABASE_URL`, JSON file fallback |

## Architecture

```mermaid
flowchart LR
    U[User: Hinglish / Devanagari / English] -->|login required| W[app.py<br/>stdlib http.server]
    W --> C[scriptbridge/core.py<br/>transliterate + phonetic normalize]
    C --> R[Phonetic BM25 + TF-IDF<br/>hand-set fusion]
    R --> V{Confidence >= 45%?}
    V -->|yes| A[Verbatim sentence + citation]
    V -->|no| X[Abstain: information not available]
    W -->|DATABASE_URL set| DB[(Postgres / Supabase<br/>scriptbridge_state JSONB row)]
    W -->|no DATABASE_URL| J[(data.json fallback)]
```

## How it works

1. **Transliteration** — Devanagari documents are converted to Roman with a
   deterministic, dependency-free transliterator.
2. **Phonetic normalization** — spelling variants Hinglish typists produce
   interchangeably are collapsed to one form: `aa→a`, `ee→i`, `oo→u`,
   `ph→f`, `v↔w`, `z→j`, doubled letters, medial/final schwa deletion.
   `chhutti`, `chutti` and `chuti` become the same token.
3. **Hybrid retrieval** — phonetic BM25 (lexical) + TF-IDF cosine, both over
   the same phonetic-normalized tokens, so Hinglish spelling variants match
   in both channels. (TF-IDF over plain tokens could not match variants
   against transliterated Devanagari and silently disabled half the hybrid.)
4. **Hand-set fusion** — a logistic-*shaped* score,
   `sigmoid(-2.6 + 3.2·BM25_norm + 1.6·TF-IDF_cosine + 2.4·token_overlap)`.
   These weights are hand-chosen, **not** the trained logistic-regression
   coefficients from the research below and not fitted on XQuAD; they only
   encode the qualitative finding that the phonetic channel should dominate
   for Roman queries. The research fusion numbers therefore do not describe
   this shipped scorer exactly.
5. **Citation-verified answer** — the answer is an exact sentence from the
   top chunk, checked verbatim against the source before it is shown,
   with document/chunk citation.
6. **Abstention** — below 45% confidence the system says the information
   is not available instead of hallucinating.
7. **Accounts + dashboard** — guests see a login-required landing page with
   no usable ask form; login and registration are separate standalone pages
   (`/login`, `/register`), never forms embedded in the homepage. Passwords
   (minimum 8 characters) are stored as PBKDF2-HMAC-SHA256 hashes with
   per-user salts, sessions are HttpOnly `SameSite=Lax` cookies (`Secure`
   when served over HTTPS), failed logins are rate-limited, and every search
   is recorded per user. After login the dashboard shows total searches,
   answered vs abstained, average confidence, documents added, last active
   time, and recent searches.
8. **Private documents** — a document you add is searchable only by your own
   account, on top of the shared sample corpus; other users cannot retrieve
   it, and ranking statistics are computed over the visible subset only.
   Limits: 20 documents per account, 20,000 characters each, 512 KiB request
   body cap. User documents live in memory and reset on server restart.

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
was best/tied-best in that experiment. Note the shipped app does **not** use
those trained coefficients — it uses the hand-set weights in step 4 above,
so the 90.0% fusion figure is a research result, not a measured score of
this exact code.

## Run it

Python 3.9+. The retrieval core is standard library only; the one
dependency (`psycopg`, in `requirements.txt`) is used only for Postgres
storage when `DATABASE_URL` is set. Without it, `python3 app.py` still
runs with local JSON storage.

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
4. Build command: `pip install -r requirements.txt`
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
  runs anywhere; swapping in BGE-M3 is the natural next step. It is lexical,
  not semantic — it only matches (phonetically normalized) tokens.
- Fusion weights are hand-set, not trained or validated on held-out data;
  the 45% abstention floor is likewise a chosen threshold, so the confidence
  percentage is a ranking score, not a calibrated probability.
- User-added documents are in-memory only (per-account private, capped as
  above) and are lost on restart/redeploy.
- Accounts, sessions and search history live in Postgres when
  `DATABASE_URL` is set (e.g. Supabase; one JSONB row,
  `scriptbridge_state`), so they survive restarts/redeploys. Without it
  they fall back to a local JSON file (`data.json`), which resets on
  Render's free tier. On Render: service → **Environment** → add
  `DATABASE_URL` with the database connection string (the same database
  can be shared with other apps; only the `scriptbridge_state` table is
  used). Never commit the connection string to Git.

## Project structure

```
scriptbridge/core.py      Transliteration, phonetic normalization, BM25 + TF-IDF, fusion, abstention
scriptbridge/accounts.py  Accounts, sessions, search history (Postgres/JSON storage)
scriptbridge/cli.py       Command-line demo
app.py                    Web UI (Python stdlib http.server): login gate, ask, dashboard, about
main.py                   CLI entry point
tests/                    unittest suite (core, accounts, web gate)
render.yaml               Render Blueprint (build, start, DATABASE_URL placeholder)
requirements.txt          psycopg — only needed for Postgres storage
```

## Routes

| Route | Access | Purpose |
|---|---|---|
| `/login`, `/register` | Guest | Standalone auth pages; guests cannot reach the app |
| `/` | Logged in | Ask a question (Hinglish / Devanagari / English), add a private document |
| `/about` | Logged in | Plain-language explanation of what the system does |
| `/ask`, `/add` | Logged in (POST) | Answer with verified citation or abstention / add private document |
| `/logout` | Logged in | End session, back to `/login` |

## Environment variables

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | For persistence | Postgres connection string (e.g. Supabase transaction pooler URI). Replace `[YOUR-PASSWORD]` **including the brackets** with the database password; URL-encode special characters (`@ # / ?`) in the password or the URL will be invalid. Never commit it. |
| `PORT` | No | Set by Render; defaults to 8000 locally. |

## Troubleshooting

- **`ModuleNotFoundError: psycopg`** — dependencies were not installed.
  Build command must be `pip install -r requirements.txt` (not empty).
- **Accounts/history reset after redeploy** — `DATABASE_URL` is not set,
  so the local JSON fallback was used.
- **Invalid database URL / connection fails** — leftover
  `[YOUR-PASSWORD]` brackets or unencoded special characters in the
  password inside `DATABASE_URL`.
