from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

import numpy as np

try:
    from gensim.models import Word2Vec
except Exception:
    Word2Vec = None


@dataclass
class EmbeddingConfig:
    embedding_size: int = 120
    window: int = 5
    min_count: int = 2
    sg: int = 1
    epochs: int = 20
    weighted_pooling: bool = True
    temporal_decay: float = 0.35
    structure_strength: float = 0.25
    structure_ngram: int = 2
    random_state: int = 42


class EmbeddingExtractor:
    def __init__(self, cfg: EmbeddingConfig):
        self.cfg = cfg
        self.model: Optional[Word2Vec] = None
        self.idf_weight = {}

    def fit(self, corpus: Iterable[str]) -> "EmbeddingExtractor":
        tokenized = [text.split() for text in corpus]
        if Word2Vec is not None:
            self.model = Word2Vec(
                sentences=tokenized,
                vector_size=self.cfg.embedding_size,
                window=self.cfg.window,
                min_count=self.cfg.min_count,
                sg=self.cfg.sg,
                workers=1,
                epochs=self.cfg.epochs,
                seed=self.cfg.random_state,
            )
        self.idf_weight = self._compute_idf(tokenized)
        return self

    def transform(self, corpus: Iterable[str]) -> np.ndarray:
        vectors: List[np.ndarray] = []
        for text in corpus:
            vectors.append(self._mail_vector(text.split()))
        return np.vstack(vectors) if vectors else np.zeros((0, self.cfg.embedding_size), dtype=float)

    def fit_transform(self, corpus: Iterable[str]) -> np.ndarray:
        self.fit(corpus)
        return self.transform(corpus)

    def _mail_vector(self, tokens: List[str]) -> np.ndarray:
        if not tokens:
            return np.zeros(self.cfg.embedding_size, dtype=float)
        vecs = []
        weights = []
        time_weights = []
        token_count = len(tokens)
        for token in tokens:
            token_vec = self._token_vector(token)
            if token_vec is None:
                continue
            vecs.append(token_vec)
            if self.cfg.weighted_pooling:
                weights.append(self.idf_weight.get(token, 1.0))
            else:
                weights.append(1.0)
        for idx in range(len(vecs)):
            progress = idx / max(1, token_count - 1)
            recency = np.exp(-self.cfg.temporal_decay * (1.0 - progress))
            time_weights.append(recency)
        if not vecs:
            return np.zeros(self.cfg.embedding_size, dtype=float)
        mat = np.vstack(vecs)
        w = np.asarray(weights, dtype=float)
        w = w / (w.sum() + 1e-12)
        semantic_vec = (mat * w[:, None]).sum(axis=0)
        tw = np.asarray(time_weights, dtype=float)
        tw = tw / (tw.sum() + 1e-12)
        temporal_vec = (mat * tw[:, None]).sum(axis=0)
        structure_vec = self._dependency_structure_vector(mat)
        return semantic_vec + self.cfg.temporal_decay * temporal_vec + self.cfg.structure_strength * structure_vec

    def _dependency_structure_vector(self, token_matrix: np.ndarray) -> np.ndarray:
        token_count = token_matrix.shape[0]
        if token_count <= 1:
            return token_matrix.mean(axis=0)
        n = max(2, int(self.cfg.structure_ngram))
        transitions = []
        for idx in range(token_count - n + 1):
            left = token_matrix[idx : idx + n - 1].mean(axis=0)
            right = token_matrix[idx + 1 : idx + n].mean(axis=0)
            transitions.append(right - left)
        if not transitions:
            transitions = [token_matrix[1] - token_matrix[0]]
        trans_mat = np.vstack(transitions)
        trend = trans_mat.mean(axis=0)
        spread = np.mean(np.abs(trans_mat), axis=0)
        return trend + 0.5 * spread

    def _token_vector(self, token: str) -> Optional[np.ndarray]:
        if self.model is not None and token in self.model.wv:
            return self.model.wv[token]
        seed = (hash(token) + self.cfg.random_state) & 0xFFFFFFFF
        rng = np.random.RandomState(seed)
        return rng.normal(0, 0.2, self.cfg.embedding_size)

    @staticmethod
    def _compute_idf(tokenized: List[List[str]]) -> dict:
        n_docs = max(1, len(tokenized))
        doc_freq = {}
        for tokens in tokenized:
            for t in set(tokens):
                doc_freq[t] = doc_freq.get(t, 0) + 1
        return {t: np.log((1 + n_docs) / (1 + c)) + 1 for t, c in doc_freq.items()}
