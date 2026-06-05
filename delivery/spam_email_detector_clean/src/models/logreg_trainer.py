from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import recall_score
from sklearn.model_selection import StratifiedKFold


@dataclass
class LogRegConfig:
    penalties: List[str]
    c_values: List[float]
    class_weight: str = "balanced"
    max_iter: int = 1200
    threshold: float = 0.35
    cv: int = 3
    ensemble_top_n: int = 2
    ensemble_temperature: float = 8.0
    random_state: int = 42


class OptimizedLogisticRegression:
    def __init__(self, cfg: LogRegConfig):
        self.cfg = cfg
        self.model: LogisticRegression | None = None
        self.ensemble_models: List[LogisticRegression] = []
        self.ensemble_weights: np.ndarray = np.asarray([], dtype=float)
        self.best_params: Dict[str, float | str] = {}

    def fit(self, x: np.ndarray, y: np.ndarray) -> "OptimizedLogisticRegression":
        best_score = -1.0
        best_model = None
        best_params = None
        scored_candidates = []
        unique_classes = np.unique(y)
        use_cv = self.cfg.cv >= 2 and len(unique_classes) >= 2
        splitter = StratifiedKFold(n_splits=self.cfg.cv, shuffle=True, random_state=self.cfg.random_state) if use_cv else None
        for penalty in self.cfg.penalties:
            solver = "saga" if penalty == "l1" else "lbfgs"
            for c_val in self.cfg.c_values:
                if use_cv and splitter is not None:
                    fold_scores = []
                    for train_idx, valid_idx in splitter.split(x, y):
                        model = LogisticRegression(
                            penalty=penalty,
                            C=float(c_val),
                            solver=solver,
                            class_weight=self.cfg.class_weight,
                            max_iter=self.cfg.max_iter,
                            random_state=self.cfg.random_state,
                        )
                        model.fit(x[train_idx], y[train_idx])
                        prob = model.predict_proba(x[valid_idx])[:, 1]
                        pred = (prob >= self.cfg.threshold).astype(int)
                        fold_scores.append(recall_score(y[valid_idx], pred, zero_division=0))
                    score = float(np.mean(fold_scores))
                else:
                    model = LogisticRegression(
                        penalty=penalty,
                        C=float(c_val),
                        solver=solver,
                        class_weight=self.cfg.class_weight,
                        max_iter=self.cfg.max_iter,
                        random_state=self.cfg.random_state,
                    )
                    model.fit(x, y)
                    prob = model.predict_proba(x)[:, 1]
                    pred = (prob >= self.cfg.threshold).astype(int)
                    score = float(recall_score(y, pred, zero_division=0))
                scored_candidates.append({"penalty": penalty, "C": float(c_val), "solver": solver, "score": score})
                if score > best_score:
                    best_score = score
                    best_model = LogisticRegression(
                        penalty=penalty,
                        C=float(c_val),
                        solver=solver,
                        class_weight=self.cfg.class_weight,
                        max_iter=self.cfg.max_iter,
                        random_state=self.cfg.random_state,
                    )
                    best_params = {"penalty": penalty, "C": float(c_val), "cv_recall": score}
        if best_model is None or best_params is None:
            raise RuntimeError("模型训练失败")
        ranked = sorted(scored_candidates, key=lambda item: item["score"], reverse=True)
        keep_n = max(1, min(int(self.cfg.ensemble_top_n), len(ranked)))
        top_candidates = ranked[:keep_n]
        self.ensemble_models = []
        raw_scores = np.asarray([float(item["score"]) for item in top_candidates], dtype=float)
        temp = max(1e-6, float(self.cfg.ensemble_temperature))
        if np.allclose(raw_scores.sum(), 0.0):
            self.ensemble_weights = np.full(keep_n, 1.0 / keep_n, dtype=float)
        else:
            logits = raw_scores * temp
            logits -= np.max(logits)
            exp_logits = np.exp(logits)
            self.ensemble_weights = exp_logits / (np.sum(exp_logits) + 1e-12)
        for item in top_candidates:
            mdl = LogisticRegression(
                penalty=str(item["penalty"]),
                C=float(item["C"]),
                solver=str(item["solver"]),
                class_weight=self.cfg.class_weight,
                max_iter=self.cfg.max_iter,
                random_state=self.cfg.random_state,
            )
            mdl.fit(x, y)
            self.ensemble_models.append(mdl)
        best_model.fit(x, y)
        self.model = best_model
        best_params["ensemble_top_n"] = keep_n
        best_params["ensemble_weights"] = [float(v) for v in self.ensemble_weights.tolist()]
        self.best_params = best_params
        return self

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("模型尚未训练")
        if self.ensemble_models:
            probs = np.vstack([mdl.predict_proba(x)[:, 1] for mdl in self.ensemble_models])
            return np.average(probs, axis=0, weights=self.ensemble_weights)
        return self.model.predict_proba(x)[:, 1]

    def predict(self, x: np.ndarray, threshold: float | None = None) -> np.ndarray:
        thr = self.cfg.threshold if threshold is None else threshold
        return (self.predict_proba(x) >= thr).astype(int)
