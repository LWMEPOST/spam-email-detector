from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from sklearn.feature_selection import VarianceThreshold, mutual_info_classif


@dataclass
class SelectorConfig:
    variance_threshold: float = 0.0001
    top_k_mi: int = 200
    class_conditional_weight: float = 0.5
    mi_weight: float = 0.5


class FeatureSelector:
    def __init__(self, cfg: SelectorConfig):
        self.cfg = cfg
        self.var_selector = VarianceThreshold(threshold=cfg.variance_threshold)
        self.selected_indices: Optional[np.ndarray] = None

    def fit(self, x: np.ndarray, y: np.ndarray) -> "FeatureSelector":
        x_var = self.var_selector.fit_transform(x)
        k = min(self.cfg.top_k_mi, x_var.shape[1]) if x_var.shape[1] else 0
        can_run_mi = x_var.shape[0] >= 5 and len(np.unique(y)) >= 2
        if k <= 0:
            self.selected_indices = np.zeros(0, dtype=int)
            return self
        if can_run_mi:
            mi_score = mutual_info_classif(x_var, y, random_state=42)
        else:
            mi_score = np.zeros(x_var.shape[1], dtype=float)
        cc_score = self._class_conditional_score(x_var, y)
        fused_score = self._normalize(mi_score) * float(self.cfg.mi_weight) + self._normalize(cc_score) * float(self.cfg.class_conditional_weight)
        self.selected_indices = np.argsort(-fused_score)[:k]
        return self

    def transform(self, x: np.ndarray) -> np.ndarray:
        x_var = self.var_selector.transform(x)
        if self.selected_indices is None:
            return x_var
        if self.selected_indices.size == 0:
            return np.zeros((x_var.shape[0], 0), dtype=float)
        return x_var[:, self.selected_indices]

    def fit_transform(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        self.fit(x, y)
        return self.transform(x)

    @staticmethod
    def _normalize(score: np.ndarray) -> np.ndarray:
        score = np.nan_to_num(score.astype(float), nan=0.0, posinf=0.0, neginf=0.0)
        s_min = float(np.min(score)) if score.size else 0.0
        s_max = float(np.max(score)) if score.size else 0.0
        if s_max - s_min < 1e-12:
            return np.zeros_like(score, dtype=float)
        return (score - s_min) / (s_max - s_min + 1e-12)

    @staticmethod
    def _class_conditional_score(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        unique = np.unique(y)
        if unique.size < 2:
            return np.zeros(x.shape[1], dtype=float)
        cls0 = x[y == unique[0]]
        cls1 = x[y == unique[-1]]
        if cls0.shape[0] == 0 or cls1.shape[0] == 0:
            return np.zeros(x.shape[1], dtype=float)
        mu_gap = np.abs(cls1.mean(axis=0) - cls0.mean(axis=0))
        sigma = cls0.std(axis=0) + cls1.std(axis=0) + 1e-6
        return mu_gap / sigma
