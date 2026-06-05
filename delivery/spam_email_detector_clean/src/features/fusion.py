from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from sklearn.preprocessing import StandardScaler


@dataclass
class FusionConfig:
    header_scale: float = 1.0


class FeatureFusion:
    def __init__(self, cfg: FusionConfig):
        self.cfg = cfg
        self.scaler = StandardScaler()

    def fit(self, text_vectors: np.ndarray, header_vectors: Optional[np.ndarray] = None) -> "FeatureFusion":
        merged = self._merge(text_vectors, header_vectors)
        self.scaler.fit(merged)
        return self

    def transform(self, text_vectors: np.ndarray, header_vectors: Optional[np.ndarray] = None) -> np.ndarray:
        merged = self._merge(text_vectors, header_vectors)
        return self.scaler.transform(merged)

    def fit_transform(self, text_vectors: np.ndarray, header_vectors: Optional[np.ndarray] = None) -> np.ndarray:
        merged = self._merge(text_vectors, header_vectors)
        return self.scaler.fit_transform(merged)

    def _merge(self, text_vectors: np.ndarray, header_vectors: Optional[np.ndarray]) -> np.ndarray:
        if header_vectors is None or header_vectors.size == 0:
            return text_vectors
        hdr = header_vectors.astype(float) * self.cfg.header_scale
        return np.hstack([text_vectors, hdr])
