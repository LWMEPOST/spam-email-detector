from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import joblib
import numpy as np
import pandas as pd

from src.preprocess.header_parser import fill_missing_headers, parse_header_features
from src.preprocess.text_cleaner import clean_corpus


def run_infer_pipeline(
    model_path: str,
    texts: Iterable[str],
    headers: Optional[pd.DataFrame] = None,
    threshold: Optional[float] = None,
) -> List[Dict[str, Any]]:
    import os
    abs_model_path = os.path.abspath(model_path.strip())
    artifact = joblib.load(abs_model_path)
    clean_cfg = artifact["clean_cfg"]
    extractor = artifact["embedding_extractor"]
    fusion = artifact["fusion"]
    selector = artifact["selector"]
    model = artifact["model"]
    header_cols = artifact.get("header_cols", [])
    thr = artifact["threshold"] if threshold is None else float(threshold)
    clean_texts = clean_corpus(list(texts), clean_cfg)
    emb = extractor.transform(clean_texts)
    if headers is None:
        header_arr = np.zeros((len(clean_texts), len(header_cols)), dtype=float)
    else:
        parsed = parse_header_features(headers)
        parsed = fill_missing_headers(parsed, header_cols)
        header_arr = parsed.to_numpy()
    fused = fusion.transform(emb, header_arr)
    x = selector.transform(fused)
    probs = model.predict_proba(x)
    preds = (probs >= thr).astype(int)
    results = []
    for txt, prob, pred in zip(clean_texts, probs, preds):
        results.append(
            {
                "text": txt,
                "spam_probability": float(prob),
                "label": int(pred),
                "risk_level": "high" if prob >= 0.7 else "medium" if prob >= thr else "low",
            }
        )
    return results


def load_infer_input(path: str) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return pd.read_csv(path)
    raise ValueError("仅支持CSV推理输入")
