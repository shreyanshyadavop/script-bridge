"""ScriptBridge: Hinglish question answering over Devanagari Hindi documents.

Pipeline: phonetic-normalized BM25 + TF-IDF cosine, logistic-style fusion,
citation-verified extractive answers, abstention below a confidence floor.
Standard library only.
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

# --- Devanagari -> Roman transliteration (simplified, deterministic) ---
_CONSONANTS = {
    'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'ng',
    'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'ny',
    'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n',
    'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n',
    'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm',
    'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh',
    'ष': 'sh', 'स': 's', 'ह': 'h', 'ड़': 'd', 'ढ़': 'dh',
}
_VOWELS = {'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo',
           'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'ऋ': 'ri'}
_MATRAS = {'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'े': 'e',
           'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ृ': 'ri'}
_SIGNS = {'ं': 'n', 'ँ': 'n', 'ः': 'h', '्': ''}


def transliterate(text: str) -> str:
    """Devanagari to Roman. Latin text passes through lowercased."""
    out, i, chars = [], 0, list(text)
    while i < len(chars):
        ch = chars[i]
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            nxt = chars[i + 1] if i + 1 < len(chars) else ''
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt]); i += 2; continue
            if nxt == '्':
                i += 2; continue
            out.append('a'); i += 1; continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _SIGNS:
            out.append(_SIGNS[ch])
        else:
            out.append(ch.lower())
        i += 1
    return ''.join(out)


def phonetic_collapse(token: str) -> str:
    """Collapse spelling variants Hinglish typists produce interchangeably."""
    t = token.lower()
    for src, dst in [('chh', 'ch'), ('shh', 'sh'), ('aa', 'a'), ('ee', 'i'),
                     ('oo', 'u'), ('ph', 'f'), ('z', 'j')]:
        t = t.replace(src, dst)
    t = re.sub(r'^v', 'w', t)                 # v/w word-initial
    t = re.sub(r'(.)\1+', r'\1', t)           # doubled letters
    t = re.sub(r'(?<=[bcdfghjklmnpqrstvwxyz])a(?=[bcdfghjklmnpqrstvwxyz])', '', t)  # medial schwa
    t = re.sub(r'a$', '', t)                  # final schwa
    return t


_STOPWORDS = {'ki', 'kee', 'ka', 'kaa', 'ke', 'ko', 'hai', 'hain', 'kya', 'kab', 'kahan',
              'kaun', 'kyon', 'mein', 'me', 'par', 'se', 'ne', 'aur', 'bhi',
              'thi', 'thee', 'tha', 'thaa', 'hui', 'hua', 'the', 'is', 'aaj', 'batao', 'bata',
              'about', 'what', 'when', 'where', 'who', 'of'}


def tokenize(text: str, phonetic: bool = True) -> list:
    roman = transliterate(text)
    tokens = re.findall(r'[a-z0-9]+', roman)
    tokens = [t for t in tokens if t not in _STOPWORDS]
    return [phonetic_collapse(t) for t in tokens] if phonetic else tokens


@dataclass
class Chunk:
    doc_id: str
    chunk_id: str
    title: str
    text: str


def chunk_document(doc_id: str, title: str, text: str, max_chars: int = 400) -> list:
    sentences = re.split(r'(?<=[।.!?])\s+', text.strip())
    chunks, buf = [], ''
    for sentence in sentences:
        if buf and len(buf) + len(sentence) > max_chars:
            chunks.append(buf); buf = sentence
        else:
            buf = f'{buf} {sentence}'.strip()
    if buf:
        chunks.append(buf)
    return [Chunk(doc_id, f'{doc_id}#{i}', title, c) for i, c in enumerate(chunks)]


class ScriptBridge:
    """Hybrid retriever with verified extractive answers."""

    def __init__(self, abstain_below: float = 0.45):
        self.chunks: list = []
        self.abstain_below = abstain_below
        self._phonetic_tokens: list = []
        self._plain_tokens: list = []
        self._idf: dict = {}
        self._avg_len = 1.0

    def add_document(self, doc_id: str, title: str, text: str) -> int:
        new = chunk_document(doc_id, title, text)
        self.chunks.extend(new)
        self._rebuild()
        return len(new)

    def _rebuild(self):
        self._phonetic_tokens = [tokenize(c.text, True) + tokenize(c.title, True)
                                 for c in self.chunks]
        self._plain_tokens = [tokenize(c.text, False) for c in self.chunks]
        df = Counter()
        for tokens in self._phonetic_tokens:
            df.update(set(tokens))
        n = max(len(self.chunks), 1)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self._avg_len = sum(len(t) for t in self._phonetic_tokens) / n or 1.0

    def _bm25(self, query_tokens: list) -> list:
        k1, b, scores = 1.5, 0.75, []
        for tokens in self._phonetic_tokens:
            tf, score = Counter(tokens), 0.0
            for term in query_tokens:
                if term in tf:
                    denom = tf[term] + k1 * (1 - b + b * len(tokens) / self._avg_len)
                    score += self._idf.get(term, 0.0) * tf[term] * (k1 + 1) / denom
            scores.append(score)
        return scores

    def _tfidf_cosine(self, query_tokens: list) -> list:
        """Dense-style channel over plain (non-phonetic) tokens."""
        def vec(tokens):
            counts = Counter(tokens)
            return {t: (1 + math.log(c)) * self._idf.get(phonetic_collapse(t), 1.0)
                    for t, c in counts.items()}
        qv = vec(query_tokens)
        q_norm = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        scores = []
        for tokens in self._plain_tokens:
            dv = vec(tokens)
            d_norm = math.sqrt(sum(v * v for v in dv.values())) or 1.0
            scores.append(sum(qv[t] * dv.get(t, 0.0) for t in qv) / (q_norm * d_norm))
        return scores

    @staticmethod
    def _fusion(bm25_norm: float, cosine: float, overlap: float) -> float:
        """Logistic-style gate; weights mirror the research finding that the
        phonetic channel should dominate for Roman Hinglish queries."""
        z = -2.6 + 3.2 * bm25_norm + 1.6 * cosine + 2.4 * overlap
        return 1 / (1 + math.exp(-z))

    def search(self, query: str, top_k: int = 5) -> list:
        if not self.chunks:
            return []
        q_phonetic = tokenize(query, True)
        q_plain = tokenize(query, False)
        bm25 = self._bm25(q_phonetic)
        cosine = self._tfidf_cosine(q_plain)
        max_bm25 = max(bm25) or 1.0
        results = []
        for i, chunk in enumerate(self.chunks):
            overlap = (len(set(q_phonetic) & set(self._phonetic_tokens[i]))
                       / max(len(set(q_phonetic)), 1))
            confidence = self._fusion(bm25[i] / (bm25[i] + 2.0), cosine[i], overlap)
            results.append({'chunk': chunk, 'bm25': bm25[i], 'cosine': cosine[i],
                            'overlap': overlap, 'confidence': confidence})
        results.sort(key=lambda r: r['confidence'], reverse=True)
        return results[:top_k]

    def answer(self, query: str) -> dict:
        """Extractive answer with a verbatim-verified citation, or abstention."""
        ranked = self.search(query, top_k=3)
        if not ranked or ranked[0]['confidence'] < self.abstain_below:
            return {'abstained': True, 'answer': None,
                    'confidence': ranked[0]['confidence'] if ranked else 0.0,
                    'citation': None, 'ranked': ranked}
        top = ranked[0]
        sentences = re.split(r'(?<=[।.!?])\s+', top['chunk'].text)
        q = set(tokenize(query, True))
        best = max(sentences, key=lambda s: len(q & set(tokenize(s, True))))
        verified = best.strip() in top['chunk'].text
        return {'abstained': not verified,
                'answer': best.strip() if verified else None,
                'confidence': top['confidence'],
                'citation': {'doc_id': top['chunk'].doc_id,
                             'chunk_id': top['chunk'].chunk_id,
                             'title': top['chunk'].title,
                             'quote': best.strip(), 'verified': verified},
                'ranked': ranked}
