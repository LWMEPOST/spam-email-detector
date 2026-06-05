from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, precision_score, recall_score


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.data.loaders import load_training_dataset, split_dataset, split_text_and_headers
from src.evaluation.baseline_compare import run_baselines
from src.evaluation.metrics import evaluate_binary, save_metrics
from src.pipeline.train_pipeline import (
    _build_dataset_heatmap_frame,
    _build_selected_feature_names,
    _build_typical_case_analysis,
    _detect_camouflage_type,
    load_config,
)
from src.preprocess.header_parser import fill_missing_headers, parse_header_features
from src.preprocess.text_cleaner import clean_corpus
from src.visualization.report_plots import (
    plot_camouflage_accuracy,
    plot_confusion,
    plot_curves,
    plot_dataset_heatmap,
    plot_feature_importance,
    plot_model_comparison,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rebuild chapter 5 reports from an existing trained model artifact."
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "configs" / "config_emails.yaml"),
        help="Path to the config file used for the original train/valid/test split.",
    )
    parser.add_argument(
        "--model-path",
        default=str(REPO_ROOT / "artifacts" / "models" / "spam_detector.joblib"),
        help="Path to the saved model artifact.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.45,
        help="Decision threshold used for chapter 5 evaluation.",
    )
    parser.add_argument(
        "--report-dir",
        default=str(REPO_ROOT / "artifacts" / "reports"),
        help="Directory for report CSV/JSON outputs.",
    )
    parser.add_argument(
        "--figure-dir",
        default=str(REPO_ROOT / "artifacts" / "figures"),
        help="Directory for figure outputs.",
    )
    parser.add_argument(
        "--summary-name",
        default="chapter5_saved_model_eval",
        help="Base filename for the summary JSON file.",
    )
    return parser.parse_args()


def log(message: str) -> None:
    print(message, flush=True)


def build_test_features(cfg: dict, artifact: dict) -> tuple:
    data_cfg = cfg["data"]
    data_result = load_training_dataset(data_cfg)
    df = data_result.data
    bundle = split_dataset(
        df,
        test_size=float(data_cfg.get("test_size", 0.2)),
        valid_size=float(data_cfg.get("valid_size", 0.1)),
        random_state=int(data_cfg.get("random_state", 42)),
    )

    clean_cfg = artifact["clean_cfg"]
    train_clean = clean_corpus(bundle.train["text"].tolist(), clean_cfg)
    test_clean = clean_corpus(bundle.test["text"].tolist(), clean_cfg)

    _, train_headers_raw = split_text_and_headers(bundle.train, data_cfg.get("header_prefix", "header_"))
    _, test_headers_raw = split_text_and_headers(bundle.test, data_cfg.get("header_prefix", "header_"))
    train_headers = parse_header_features(train_headers_raw)
    test_headers = parse_header_features(test_headers_raw)
    header_cols = artifact.get("header_cols", list(train_headers.columns))
    train_headers = fill_missing_headers(train_headers, header_cols)
    test_headers = fill_missing_headers(test_headers, header_cols)

    extractor = artifact["embedding_extractor"]
    fusion = artifact["fusion"]
    selector = artifact["selector"]

    test_emb = extractor.transform(test_clean)
    test_fused = fusion.transform(test_emb, test_headers.to_numpy())
    x_test = selector.transform(test_fused)

    return data_result, bundle, train_clean, test_clean, train_headers, x_test


def build_camouflage_report(test_frame: pd.DataFrame, y_pred: np.ndarray) -> pd.DataFrame:
    frame = test_frame.copy()
    frame["camouflage_type"] = [
        _detect_camouflage_type(text) for text in frame["text"].fillna("").astype(str).tolist()
    ]
    report = (
        frame.assign(pred=y_pred)
        .groupby("camouflage_type")
        .apply(
            lambda part: pd.Series(
                {
                    "support": int(len(part)),
                    "accuracy": float((part["pred"].to_numpy() == part["label"].to_numpy()).mean()),
                    "precision": float(
                        precision_score(part["label"].to_numpy(), part["pred"].to_numpy(), zero_division=0)
                    ),
                    "recall": float(
                        recall_score(part["label"].to_numpy(), part["pred"].to_numpy(), zero_division=0)
                    ),
                }
            )
        )
        .reset_index()
        .sort_values(["support", "accuracy"], ascending=[False, False])
    )
    return report


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    artifact = joblib.load(args.model_path)
    report_dir = Path(args.report_dir)
    figure_dir = Path(args.figure_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    figure_dir.mkdir(parents=True, exist_ok=True)

    log("[1/5] Rebuilding test split and loading saved model artifact")
    data_result, bundle, train_clean, test_clean, train_headers, x_test = build_test_features(cfg, artifact)

    log("[2/5] Running saved model on test split with requested threshold")
    model = artifact["model"]
    y_true = bundle.test["label"].to_numpy()
    y_prob = model.predict_proba(x_test)
    threshold = float(args.threshold)
    y_pred = (y_prob >= threshold).astype(int)
    metrics = evaluate_binary(y_true, y_prob, threshold=threshold)
    metrics["accuracy"] = float(accuracy_score(y_true, y_pred))
    metrics["artifact_training_threshold"] = float(artifact.get("threshold", 0.35))

    save_metrics(metrics, str(report_dir), name="vector_lr")

    log("[3/5] Rebuilding baseline comparison and chapter 5 figures")
    baseline_df = run_baselines(
        pd.Series(train_clean),
        bundle.train["label"].to_numpy(),
        pd.Series(test_clean),
        y_true,
        threshold=threshold,
    )
    baseline_path = report_dir / "baseline_compare.csv"
    baseline_df.to_csv(baseline_path, index=False, encoding="utf-8-sig")

    figure_info = {"confusion_matrix": plot_confusion(y_true, y_prob, threshold, str(figure_dir))}
    figure_info.update(plot_curves(y_true, y_prob, str(figure_dir)))
    compare_df = pd.concat([pd.DataFrame([{"model": "vector_lr", **metrics}]), baseline_df], ignore_index=True)
    figure_info["model_comparison"] = plot_model_comparison(compare_df, str(figure_dir))

    emb_dim = int(getattr(artifact["embedding_extractor"].cfg, "embedding_size", 0))
    feature_names = _build_selected_feature_names(emb_dim, artifact.get("header_cols", []), artifact["selector"])
    coef = (
        np.asarray(model.model.coef_[0], dtype=float).tolist()
        if getattr(model, "model", None) is not None and hasattr(model.model, "coef_")
        else []
    )
    figure_info["feature_importance"] = plot_feature_importance(feature_names, coef, str(figure_dir))

    heatmap_df = _build_dataset_heatmap_frame(
        full_df=data_result.data,
        train_df=bundle.train,
        valid_df=bundle.valid,
        test_df=bundle.test,
    )
    (report_dir / "dataset_heatmap_data.csv").write_text(heatmap_df.to_csv(), encoding="utf-8-sig")
    figure_info["dataset_effect_heatmap"] = plot_dataset_heatmap(heatmap_df, str(figure_dir))

    camouflage_df = build_camouflage_report(bundle.test, y_pred)
    camouflage_path = report_dir / "camouflage_type_accuracy.csv"
    camouflage_path.write_text(camouflage_df.to_csv(index=False), encoding="utf-8-sig")
    figure_info["camouflage_type_accuracy"] = plot_camouflage_accuracy(camouflage_df, str(figure_dir))

    typical_case_report = _build_typical_case_analysis(
        x_test=x_test,
        model=model,
        feature_names=feature_names,
        test_frame=bundle.test.assign(
            camouflage_type=[
                _detect_camouflage_type(text)
                for text in bundle.test["text"].fillna("").astype(str).tolist()
            ]
        ),
        y_true=y_true,
        y_pred=y_pred,
        y_prob=y_prob,
    )
    (report_dir / "typical_case_analysis.json").write_text(
        json.dumps(typical_case_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    log("[4/5] Writing chapter 5 evaluation summary")
    summary = {
        "config_path": str(Path(args.config).resolve()),
        "model_path": str(Path(args.model_path).resolve()),
        "artifact_training_threshold": float(artifact.get("threshold", 0.35)),
        "evaluation_threshold": threshold,
        "split": {
            "train_count": int(len(bundle.train)),
            "valid_count": int(len(bundle.valid)),
            "test_count": int(len(bundle.test)),
            "test_ham_count": int((bundle.test["label"] == 0).sum()),
            "test_spam_count": int((bundle.test["label"] == 1).sum()),
        },
        "vector_lr_metrics": metrics,
        "baseline_metrics": baseline_df.to_dict(orient="records"),
        "figures": figure_info,
    }
    summary_path = report_dir / f"{args.summary_name}.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    log("[5/5] Completed")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
