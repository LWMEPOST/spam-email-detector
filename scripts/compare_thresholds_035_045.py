from __future__ import annotations

import argparse
import csv
import sys
import time
import warnings
from pathlib import Path

from sklearn.metrics import f1_score, precision_score, recall_score


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.data.loaders import load_training_dataset, split_dataset, split_text_and_headers
from src.features.embeddings import EmbeddingConfig, EmbeddingExtractor
from src.features.feature_selector import FeatureSelector, SelectorConfig
from src.features.fusion import FeatureFusion, FusionConfig
from src.models.logreg_trainer import LogRegConfig, OptimizedLogisticRegression
from src.pipeline.train_pipeline import load_config
from src.preprocess.header_parser import fill_missing_headers, parse_header_features
from src.preprocess.text_cleaner import CleanConfig, clean_corpus


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare threshold 0.35 and 0.45 on valid/test sets.")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "configs" / "config_emails.yaml"),
        help="Path to the training config file.",
    )
    parser.add_argument(
        "--thresholds",
        nargs="+",
        type=float,
        default=[0.35, 0.45],
        help="Thresholds to compare.",
    )
    parser.add_argument(
        "--output",
        default=str(REPO_ROOT / "artifacts" / "reports" / "threshold_035_045_compare.csv"),
        help="CSV output path.",
    )
    return parser.parse_args()


def log_step(step: int, total: int, message: str, start_time: float) -> None:
    elapsed = time.time() - start_time
    print(f"[{step}/{total}] {message}  (elapsed: {elapsed:.1f}s)", flush=True)


def log_detail(message: str, start_time: float) -> None:
    elapsed = time.time() - start_time
    print(f"    - {message}  (elapsed: {elapsed:.1f}s)", flush=True)


def build_features(cfg: dict, start_time: float) -> tuple:
    data_cfg = cfg["data"]
    log_detail("Loading dataset from config path", start_time)
    data_result = load_training_dataset(data_cfg)
    df = data_result.data

    log_detail("Building train/valid/test split", start_time)
    bundle = split_dataset(
        df,
        test_size=float(data_cfg.get("test_size", 0.2)),
        valid_size=float(data_cfg.get("valid_size", 0.1)),
        random_state=int(data_cfg.get("random_state", 42)),
    )

    log_detail("Cleaning train/valid/test texts", start_time)
    clean_cfg = CleanConfig(**cfg["preprocess"])
    train_clean = clean_corpus(bundle.train["text"].tolist(), clean_cfg)
    valid_clean = clean_corpus(bundle.valid["text"].tolist(), clean_cfg)
    test_clean = clean_corpus(bundle.test["text"].tolist(), clean_cfg)

    log_detail("Parsing header features", start_time)
    _, train_headers_raw = split_text_and_headers(bundle.train, data_cfg.get("header_prefix", "header_"))
    _, valid_headers_raw = split_text_and_headers(bundle.valid, data_cfg.get("header_prefix", "header_"))
    _, test_headers_raw = split_text_and_headers(bundle.test, data_cfg.get("header_prefix", "header_"))

    train_headers = parse_header_features(train_headers_raw)
    valid_headers = parse_header_features(valid_headers_raw)
    test_headers = parse_header_features(test_headers_raw)

    header_cols = list(train_headers.columns)
    train_headers = fill_missing_headers(train_headers, header_cols)
    valid_headers = fill_missing_headers(valid_headers, header_cols)
    test_headers = fill_missing_headers(test_headers, header_cols)

    log_detail("Training Word2Vec and generating train embeddings (this is the slowest step)", start_time)
    emb_cfg = EmbeddingConfig(**cfg["vectorizer"], random_state=int(data_cfg.get("random_state", 42)))
    extractor = EmbeddingExtractor(emb_cfg)
    train_emb = extractor.fit_transform(train_clean)

    log_detail("Generating valid/test embeddings", start_time)
    valid_emb = extractor.transform(valid_clean)
    test_emb = extractor.transform(test_clean)

    log_detail("Running feature fusion", start_time)
    fusion = FeatureFusion(FusionConfig(**cfg["fusion"]))
    train_fused = fusion.fit_transform(train_emb, train_headers.to_numpy())
    valid_fused = fusion.transform(valid_emb, valid_headers.to_numpy())
    test_fused = fusion.transform(test_emb, test_headers.to_numpy())

    log_detail("Running feature selection", start_time)
    selector = FeatureSelector(SelectorConfig(**cfg["feature_selection"]))
    x_train = selector.fit_transform(train_fused, bundle.train["label"].to_numpy())
    x_valid = selector.transform(valid_fused)
    x_test = selector.transform(test_fused)

    return bundle, x_train, x_valid, x_test


def train_model(cfg: dict, x_train, y_train) -> OptimizedLogisticRegression:
    model_cfg = cfg["model"].copy()
    positive_count = int((y_train == 1).sum())
    negative_count = int((y_train == 0).sum())
    min_class_count = min(positive_count, negative_count)
    requested_cv = int(model_cfg.get("cv", 3))
    model_cfg["cv"] = min(requested_cv, min_class_count) if min_class_count >= 2 else 0
    model = OptimizedLogisticRegression(LogRegConfig(**model_cfg))
    model.fit(x_train, y_train)
    return model


def evaluate_thresholds(model, x_valid, y_valid, x_test, y_test, thresholds: list[float]) -> list[dict]:
    valid_prob = model.predict_proba(x_valid)
    test_prob = model.predict_proba(x_test)
    rows = []
    for thr in thresholds:
        valid_pred = (valid_prob >= thr).astype(int)
        test_pred = (test_prob >= thr).astype(int)
        rows.append(
            {
                "threshold": round(float(thr), 4),
                "valid_recall": recall_score(y_valid, valid_pred, zero_division=0),
                "valid_precision": precision_score(y_valid, valid_pred, zero_division=0),
                "valid_f1": f1_score(y_valid, valid_pred, zero_division=0),
                "test_recall": recall_score(y_test, test_pred, zero_division=0),
                "test_precision": precision_score(y_test, test_pred, zero_division=0),
                "test_f1": f1_score(y_test, test_pred, zero_division=0),
            }
        )
    return rows


def save_csv(rows: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def print_result(rows: list[dict], output_path: Path) -> None:
    print(f"saved: {output_path}")
    print("threshold,valid_recall,valid_precision,valid_f1,test_recall,test_precision,test_f1")
    for row in rows:
        print(
            "{threshold:.2f},{valid_recall:.4f},{valid_precision:.4f},{valid_f1:.4f},"
            "{test_recall:.4f},{test_precision:.4f},{test_f1:.4f}".format(**row)
        )


def main() -> None:
    warnings.filterwarnings("ignore")
    start_time = time.time()
    total_steps = 7

    log_step(1, total_steps, "Loading arguments and config", start_time)
    args = parse_args()
    cfg = load_config(args.config)

    log_step(2, total_steps, "Loading dataset and building train/valid/test split", start_time)
    bundle, x_train, x_valid, x_test = build_features(cfg, start_time)

    y_train = bundle.train["label"].to_numpy()
    y_valid = bundle.valid["label"].to_numpy()
    y_test = bundle.test["label"].to_numpy()

    log_step(3, total_steps, "Training logistic regression model", start_time)
    model = train_model(cfg, x_train, y_train)

    log_step(4, total_steps, "Evaluating threshold candidates", start_time)
    rows = evaluate_thresholds(model, x_valid, y_valid, x_test, y_test, args.thresholds)

    log_step(5, total_steps, "Saving CSV report", start_time)
    output_path = Path(args.output)
    save_csv(rows, output_path)

    log_step(6, total_steps, "Printing comparison summary", start_time)
    print_result(rows, output_path)

    log_step(7, total_steps, "Done", start_time)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(
            "\n已手动中断脚本。当前通常是停在 Word2Vec 训练或特征构建阶段，"
            "这两个阶段耗时较长。若终端仍在持续打印进度，请等待其完成后再决定是否停止。",
            flush=True,
        )
