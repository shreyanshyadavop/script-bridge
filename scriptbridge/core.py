"""ScriptBridge: Hinglish question answering over Devanagari Hindi documents.

Pipeline: phonetic-normalized BM25 + phonetic-normalized TF-IDF cosine,
hand-set logistic-shaped fusion (see _fusion), citation-verified extractive
answers, abstention below a confidence floor. Standard library only.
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
    # None = shared/sample corpus, visible to everyone. A non-None owner
    # means only that owner may retrieve the chunk (see search(owner=...)).
    owner: str = None


def chunk_document(doc_id: str, title: str, text: str, max_chars: int = 400,
                   owner: str = None) -> list:
    sentences = re.split(r'(?<=[।.!?])\s+', text.strip())
    # Hard-split any single sentence longer than the chunk cap so one huge
    # unpunctuated document cannot become one unbounded chunk.
    pieces = []
    for sentence in sentences:
        while len(sentence) > max_chars:
            pieces.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        if sentence:
            pieces.append(sentence)
    chunks, buf = [], ''
    for sentence in pieces:
        if buf and len(buf) + len(sentence) > max_chars:
            chunks.append(buf); buf = sentence
        else:
            buf = f'{buf} {sentence}'.strip()
    if buf:
        chunks.append(buf)
    return [Chunk(doc_id, f'{doc_id}#{i}', title, c, owner) for i, c in enumerate(chunks)]


class ScriptBridge:
    """Hybrid retriever with verified extractive answers."""

    def __init__(self, abstain_below: float = 0.45):
        self.chunks: list = []
        self.abstain_below = abstain_below
        # Both channels index the same phonetic-normalized tokens. TF-IDF over
        # plain tokens could not match Hinglish spelling variants against
        # transliterated Devanagari, which silently disabled half the hybrid.
        self._phonetic_tokens: list = []

    def add_document(self, doc_id: str, title: str, text: str, owner: str = None) -> int:
        new = chunk_document(doc_id, title, text, owner=owner)
        self.chunks.extend(new)
        self._rebuild()
        return len(new)

    def document_count(self, owner: str) -> int:
        return len({c.doc_id for c in self.chunks if c.owner == owner})

    def visible_chunk_count(self, owner: str = None) -> int:
        return sum(1 for c in self.chunks if self._visible(c, owner))

    @staticmethod
    def _visible(chunk, owner) -> bool:
        # Shared/sample chunks (owner None) are visible to all; a user's own
        # chunks only to that user. owner=None (library/CLI use) sees all.
        return owner is None or chunk.owner is None or chunk.owner == owner

    def _rebuild(self):
        self._phonetic_tokens = [tokenize(c.text, True) + tokenize(c.title, True)
                                 for c in self.chunks]

    def _stats(self, indices):
        """IDF / average length over the visible subset only, so another
        user's documents cannot influence (or leak through) ranking stats."""
        df = Counter()
        for i in indices:
            df.update(set(self._phonetic_tokens[i]))
        n = max(len(indices), 1)
        idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        avg_len = sum(len(self._phonetic_tokens[i]) for i in indices) / n or 1.0
        return idf, avg_len

    def _bm25(self, query_tokens: list, indices, idf, avg_len) -> dict:
        k1, b, scores = 1.5, 0.75, {}
        for i in indices:
            tokens = self._phonetic_tokens[i]
            tf, score = Counter(tokens), 0.0
            for term in query_tokens:
                if term in tf:
                    denom = tf[term] + k1 * (1 - b + b * len(tokens) / avg_len)
                    score += idf.get(term, 0.0) * tf[term] * (k1 + 1) / denom
            scores[i] = score
        return scores

    def _tfidf_cosine(self, query_tokens: list, indices, idf) -> dict:
        """TF-IDF cosine over phonetic-normalized tokens (same tokens as BM25,
        so Hinglish spelling variants match in this channel too)."""
        def vec(tokens):
            counts = Counter(tokens)
            return {t: (1 + math.log(c)) * idf.get(t, 1.0)
                    for t, c in counts.items()}
        qv = vec(query_tokens)
        q_norm = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        scores = {}
        for i in indices:
            dv = vec(self._phonetic_tokens[i])
            d_norm = math.sqrt(sum(v * v for v in dv.values())) or 1.0
            scores[i] = sum(qv[t] * dv.get(t, 0.0) for t in qv) / (q_norm * d_norm)
        return scores

    @staticmethod
    def _fusion(bm25_norm: float, cosine: float, overlap: float) -> float:
        """Logistic-shaped fusion with HAND-SET weights (-2.6 bias, 3.2 BM25,
        1.6 TF-IDF cosine, 2.4 token overlap). These are not the trained
        logistic-regression coefficients from the research notebook and were
        not fitted on XQuAD; they only encode the qualitative finding that
        the phonetic channel should dominate for Roman Hinglish queries."""
        z = -2.6 + 3.2 * bm25_norm + 1.6 * cosine + 2.4 * overlap
        return 1 / (1 + math.exp(-z))

    def search(self, query: str, top_k: int = 5, owner: str = None) -> list:
        indices = [i for i, c in enumerate(self.chunks) if self._visible(c, owner)]
        if not indices:
            return []
        q_phonetic = tokenize(query, True)
        idf, avg_len = self._stats(indices)
        bm25 = self._bm25(q_phonetic, indices, idf, avg_len)
        cosine = self._tfidf_cosine(q_phonetic, indices, idf)
        results = []
        for i in indices:
            chunk = self.chunks[i]
            overlap = (len(set(q_phonetic) & set(self._phonetic_tokens[i]))
                       / max(len(set(q_phonetic)), 1))
            confidence = self._fusion(bm25[i] / (bm25[i] + 2.0), cosine[i], overlap)
            results.append({'chunk': chunk, 'bm25': bm25[i], 'cosine': cosine[i],
                            'overlap': overlap, 'confidence': confidence})
        results.sort(key=lambda r: r['confidence'], reverse=True)
        return results[:top_k]

    def answer(self, query: str, owner: str = None) -> dict:
        """Extractive answer with a verbatim-verified citation, or abstention.
        owner restricts retrieval to the shared corpus plus that owner's docs."""
        ranked = self.search(query, top_k=3, owner=owner)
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
