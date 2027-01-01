"""Hybrid retrieval components: BM25, dense LSA baseline, metadata ranking, and RRF.

Three complementary signals are combined with Reciprocal Rank Fusion (RRF):
1. ``BM25``: exact lexical term matching with term-frequency saturation and
   document-length normalization. Strong for names, dates, and exact phrases.
2. ``DenseBaseline``: corpus-fitted TF-IDF projected with truncated SVD
   (Latent Semantic Analysis / LSA) and scored via cosine similarity.
   **Honest disclosure:** this produces true dense floating-point vectors, but
   it is an unsupervised offline LSA model — *not* a pretrained neural sentence
   transformer.
3. ``MetadataRetriever``: structured signal over ``speaker``, ``subject``,
   ``session_id``, and ``timestamp`` tokens, rewarding exact subject matches.

Every retriever independently calls ``is_retrievable`` on construction so no
deleted or off-record record can enter any index, even if invoked directly.
"""
import math
import re
from collections import Counter
from typing import Iterable

from .models import Record
from .privacy import is_retrievable


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization shared across lexical, LSA, and metadata indexes."""
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    """Okapi BM25 lexical retriever over record text, subject, and speaker fields.

    Scoring formula for each unique query term ``t`` appearing ``f`` times in
    document ``d`` of length ``dl``:
        IDF(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
        score += IDF(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))

    ``k1=1.5`` controls term-frequency saturation and ``b=0.75`` normalizes
    document length (standard Okapi defaults).
    """

    def __init__(self, records: Iterable[Record], k1: float = 1.5, b: float = 0.75):
        # Hard privacy gate before building inverted term frequencies or doc counts.
        self.records = {r.id: r for r in records if is_retrievable(r)}
        self.k1, self.b = k1, b
        self.docs = {
            rid: Counter(tokenize(r.text + " " + r.subject + " " + r.speaker))
            for rid, r in self.records.items()
        }
        self.lengths = {rid: sum(tokens.values()) for rid, tokens in self.docs.items()}
        self.avgdl = sum(self.lengths.values()) / max(1, len(self.lengths))
        df = Counter()
        for tokens in self.docs.values():
            df.update(tokens.keys())
        self.df = df
        self.n = len(self.docs)

    def search(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        """Return up to ``limit`` positive-scoring ``(record_id, bm25_score)`` pairs."""
        scores = []
        qterms = tokenize(query)
        for rid, terms in self.docs.items():
            score = 0.0
            dl = self.lengths[rid]
            for term in set(qterms):
                freq = terms[term]
                if not freq:
                    continue
                # Using log(1 + ...) keeps IDF non-negative on small corpora.
                idf = math.log(1 + (self.n - self.df[term] + 0.5) / (self.df[term] + 0.5))
                denom = freq + self.k1 * (1 - self.b + self.b * dl / max(self.avgdl, 1))
                score += idf * freq * (self.k1 + 1) / denom
            if score > 0:
                scores.append((rid, score))
        # Break score ties deterministically by record ID.
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:limit]


class DenseBaseline:
    """Corpus-fitted TF-IDF + truncated-SVD latent semantic dense embeddings.

    This is an unsupervised LSA baseline — **not** a pretrained neural encoder.
    It produces genuine low-dimensional dense vectors while remaining offline,
    deterministic, and free of external model downloads.
    """

    def __init__(self, records: Iterable[Record], max_components: int = 16):
        import numpy as np

        # Hard privacy gate before computing vocabulary, IDF, or SVD factors.
        self.records = {r.id: r for r in records if is_retrievable(r)}
        self.ids = sorted(self.records)
        docs = [
            tokenize(self.records[rid].text + " " + self.records[rid].subject)
            for rid in self.ids
        ]
        vocabulary = sorted({token for doc in docs for token in doc})
        self.vocabulary = {term: index for index, term in enumerate(vocabulary)}
        self.idf = np.zeros(len(vocabulary), dtype=float)
        matrix = np.zeros((len(docs), len(vocabulary)), dtype=float)

        # Smooth IDF avoids division by zero and mirrors scikit-learn's formulation.
        for j, term in enumerate(vocabulary):
            df = sum(1 for doc in docs if term in set(doc))
            self.idf[j] = math.log((1 + len(docs)) / (1 + df)) + 1.0

        # Build the length-normalized TF-IDF document-term matrix.
        for i, doc in enumerate(docs):
            counts = Counter(doc)
            length = max(1, len(doc))
            for term, count in counts.items():
                j = self.vocabulary[term]
                matrix[i, j] = (count / length) * self.idf[j]

        # Truncated SVD: M ≈ U_r * Sigma_r * V_r^T. Document embeddings are
        # U_r * Sigma_r; queries are projected into the same space via V_r^T.
        if matrix.size and min(matrix.shape) >= 2:
            rank = max(1, min(max_components, matrix.shape[0] - 1, matrix.shape[1]))
            u, singular, vh = np.linalg.svd(matrix, full_matrices=False)
            self.components = vh[:rank, :]
            self.vectors = u[:, :rank] * singular[:rank]
        else:
            self.components = np.zeros((0, len(vocabulary)), dtype=float)
            self.vectors = np.zeros((len(docs), 0), dtype=float)
        self._np = np

    def _encode(self, text: str):
        """Encode arbitrary text into the fitted LSA space using the corpus vocabulary/IDF."""
        np = self._np
        counts = Counter(tokenize(text))
        vector = np.zeros(len(self.vocabulary), dtype=float)
        length = max(1, sum(counts.values()))
        for term, count in counts.items():
            index = self.vocabulary.get(term)
            if index is not None:
                vector[index] = (count / length) * self.idf[index]
        if self.components.shape[0] == 0:
            return vector
        return vector @ self.components.T

    def search(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        """Rank eligible documents by cosine similarity in the truncated-SVD space.

        Note: returns up to ``limit`` entries including zero-similarity ties so
        the dense-only baseline always emits a full ranked candidate list. On a
        tiny corpus this can contribute weak tail ranks into RRF (documented as
        a small-corpus trade-off in ``decisions.md``).
        """
        np = self._np
        query_vector = self._encode(query)
        q_norm = np.linalg.norm(query_vector)
        scores = []
        for index, rid in enumerate(self.ids):
            doc_vector = self.vectors[index]
            denom = q_norm * np.linalg.norm(doc_vector)
            score = float(np.dot(query_vector, doc_vector) / denom) if denom > 1e-12 else 0.0
            scores.append((rid, score))
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:limit]


class MetadataRetriever:
    """Structured metadata retriever over speaker, subject, session, and timestamp."""

    def __init__(self, records: Iterable[Record]):
        self.records = {r.id: r for r in records if is_retrievable(r)}

    def search(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        """Score records by metadata token overlap plus a +2.0 exact subject-name boost."""
        tokens = set(tokenize(query))
        scored = []
        for rid, record in self.records.items():
            metadata = set(tokenize(f"{record.speaker} {record.subject} {record.session_id} {record.timestamp}"))
            score = float(len(tokens & metadata))
            # Exact subject-name matches carry stronger intent than incidental tokens.
            if record.subject.casefold() in query.casefold():
                score += 2.0
            if score > 0:
                scored.append((rid, score))
        return sorted(scored, key=lambda item: (-item[1], item[0]))[:limit]


def rrf(rankings: Iterable[list[tuple[str, float]]], k: int = 60) -> list[str]:
    """Combine heterogeneous ranked lists via Reciprocal Rank Fusion (RRF).

    Formula:
        RRF(d) = sum_i 1 / (k + rank_i(d))

    Why RRF over a weighted score sum? BM25 scores are unbounded, cosine
    similarities lie in [-1, 1], and metadata counts are integers. RRF uses
    only ordinal rank positions, avoiding brittle score calibration on a small
    corpus. ``k=60`` is the standard smoothing constant (Cormack et al., 2009).
    """
    fused = Counter()
    for ranking in rankings:
        for rank, (record_id, _) in enumerate(ranking, 1):
            fused[record_id] += 1.0 / (k + rank)
    return [rid for rid, _ in sorted(fused.items(), key=lambda x: (-x[1], x[0]))]
