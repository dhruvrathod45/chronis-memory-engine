"""BM25, deterministic vector-style baseline, metadata retrieval, and RRF."""
import math
import re
from collections import Counter
from typing import Iterable

from .models import Record
from .privacy import is_retrievable


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    def __init__(self, records: Iterable[Record], k1: float = 1.5, b: float = 0.75):
        self.records = {r.id: r for r in records if is_retrievable(r)}
        self.k1, self.b = k1, b
        self.docs = {rid: Counter(tokenize(r.text + " " + r.subject + " " + r.speaker))
                     for rid, r in self.records.items()}
        self.lengths = {rid: sum(tokens.values()) for rid, tokens in self.docs.items()}
        self.avgdl = sum(self.lengths.values()) / max(1, len(self.lengths))
        df = Counter()
        for tokens in self.docs.values():
            df.update(tokens.keys())
        self.df = df
        self.n = len(self.docs)

    def search(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        scores = []
        qterms = tokenize(query)
        for rid, terms in self.docs.items():
            score = 0.0
            dl = self.lengths[rid]
            for term in set(qterms):
                freq = terms[term]
                if not freq:
                    continue
                idf = math.log(1 + (self.n - self.df[term] + 0.5) / (self.df[term] + 0.5))
                denom = freq + self.k1 * (1 - self.b + self.b * dl / max(self.avgdl, 1))
                score += idf * freq * (self.k1 + 1) / denom
            if score > 0:
                scores.append((rid, score))
        return sorted(scores, key=lambda item: (-item[1], item[0]))[:limit]


class DenseBaseline:
    """Corpus-fitted TF-IDF + truncated-SVD latent semantic dense embeddings.

    This is an unsupervised LSA baseline, not a pretrained neural encoder. It
    produces actual dense vectors while remaining reproducible and offline.
    """

    def __init__(self, records: Iterable[Record], max_components: int = 16):
        import numpy as np

        self.records = {r.id: r for r in records if is_retrievable(r)}
        self.ids = sorted(self.records)
        docs = [tokenize(self.records[rid].text + " " + self.records[rid].subject)
                for rid in self.ids]
        vocabulary = sorted({token for doc in docs for token in doc})
        self.vocabulary = {term: index for index, term in enumerate(vocabulary)}
        self.idf = np.zeros(len(vocabulary), dtype=float)
        matrix = np.zeros((len(docs), len(vocabulary)), dtype=float)
        for j, term in enumerate(vocabulary):
            df = sum(1 for doc in docs if term in set(doc))
            self.idf[j] = math.log((1 + len(docs)) / (1 + df)) + 1.0
        for i, doc in enumerate(docs):
            counts = Counter(doc)
            length = max(1, len(doc))
            for term, count in counts.items():
                j = self.vocabulary[term]
                matrix[i, j] = (count / length) * self.idf[j]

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
    """A separate metadata signal over speaker, subject, session and timestamp."""

    def __init__(self, records: Iterable[Record]):
        self.records = {r.id: r for r in records if is_retrievable(r)}

    def search(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        tokens = set(tokenize(query))
        scored = []
        for rid, record in self.records.items():
            metadata = set(tokenize(f"{record.speaker} {record.subject} {record.session_id} {record.timestamp}"))
            score = float(len(tokens & metadata))
            # An exact subject-name hit is more valuable than a coincidental token.
            if record.subject.casefold() in query.casefold():
                score += 2.0
            if score > 0:
                scored.append((rid, score))
        return sorted(scored, key=lambda item: (-item[1], item[0]))[:limit]


def rrf(rankings: Iterable[list[tuple[str, float]]], k: int = 60) -> list[str]:
    """Reciprocal Rank Fusion: score(d) = sum(1 / (k + rank_i))."""
    fused = Counter()
    for ranking in rankings:
        for rank, (record_id, _) in enumerate(ranking, 1):
            fused[record_id] += 1.0 / (k + rank)
    return [rid for rid, _ in sorted(fused.items(), key=lambda x: (-x[1], x[0]))]
