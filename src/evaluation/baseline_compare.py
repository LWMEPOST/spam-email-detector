from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB

from src.evaluation.metrics import evaluate_binary


def run_baselines(
    train_texts: pd.Series,
    train_labels: np.ndarray,
    test_texts: pd.Series,
    test_labels: np.ndarray,
    threshold: float = 0.35,
) -> pd.DataFrame:
    vectorizer = TfidfVectorizer(max_features=2000, ngram_range=(1, 2))
    x_train = vectorizer.fit_transform(train_texts.tolist())
    x_test = vectorizer.transform(test_texts.tolist())
    rows = []
    lr = LogisticRegression(max_iter=1000, class_weight="balanced")
    lr.fit(x_train, train_labels)
    lr_prob = lr.predict_proba(x_test)[:, 1]
    lr_metrics = evaluate_binary(test_labels, lr_prob, threshold=threshold)
    rows.append({"model": "tfidf_lr", **lr_metrics})
    nb = MultinomialNB(alpha=0.5)
    nb.fit(x_train, train_labels)
    nb_prob = nb.predict_proba(x_test)[:, 1]
    nb_metrics = evaluate_binary(test_labels, nb_prob, threshold=threshold)
    rows.append({"model": "multinomial_nb", **nb_metrics})
    return pd.DataFrame(rows)
