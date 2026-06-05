from __future__ import annotations

import argparse
import json
import os

from src.pipeline.infer_pipeline import load_infer_input, run_infer_pipeline


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="artifacts/models/spam_detector.joblib")
    parser.add_argument("--input", required=True)
    parser.add_argument("--threshold", type=float, default=None)
    args = parser.parse_args()
    df = load_infer_input(args.input)
    headers = df[[c for c in df.columns if c.startswith("header_")]] if any(c.startswith("header_") for c in df.columns) else None
    results = run_infer_pipeline(args.model, texts=df["text"].fillna("").astype(str).tolist(), headers=headers, threshold=args.threshold)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
