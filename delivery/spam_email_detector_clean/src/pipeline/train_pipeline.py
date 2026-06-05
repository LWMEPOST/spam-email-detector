from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import accuracy_score, precision_score, recall_score

from src.data.loaders import load_training_dataset, split_dataset, split_text_and_headers
from src.evaluation.baseline_compare import run_baselines
from src.evaluation.metrics import evaluate_binary, save_metrics
from src.features.embeddings import EmbeddingConfig, EmbeddingExtractor
from src.features.feature_selector import FeatureSelector, SelectorConfig
from src.features.fusion import FeatureFusion, FusionConfig
from src.models.logreg_trainer import LogRegConfig, OptimizedLogisticRegression
from src.preprocess.header_parser import fill_missing_headers, parse_header_features
from src.preprocess.text_cleaner import CleanConfig, clean_corpus
from src.visualization.report_plots import (
    plot_camouflage_accuracy,
    plot_confusion,
    plot_curves,
    plot_dataset_heatmap,
    plot_feature_importance,
    plot_model_comparison,
)


def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _build_methodology_trace(
    *,
    cfg: Dict[str, Any],
    train_emb: np.ndarray,
    train_headers: pd.DataFrame,
    train_fused: np.ndarray,
    x_train: np.ndarray,
    label_dist: Dict[str, int],
    requested_cv: int,
    actual_cv: int,
    min_class_count: int,
    best_params: Dict[str, Any],
) -> Dict[str, Any]:
    vector_cfg = cfg["vectorizer"]
    fusion_cfg = cfg["fusion"]
    selector_cfg = cfg["feature_selection"]
    model_cfg = cfg["model"]
    method_summary = (
        "先使用 Word2Vec 将邮件文本映射到连续语义空间，提升对同义替换、字符变形等伪装表达的鲁棒性；"
        "再融合邮件头结构化特征并进行标准化与特征筛选，保留高信息增益信号；"
        "最终采用可解释性强的逻辑回归，通过 L1/L2 正则与阈值偏置在召回优先场景中稳定决策。"
    )
    fusion_motivation = (
        "词向量负责建模上下文语义，逻辑回归负责线性可解释决策边界与概率输出，"
        "二者结合兼顾泛化能力、可解释性与工程落地成本。"
    )
    return {
        "method_summary": method_summary,
        "fusion_motivation": fusion_motivation,
        "evidence": {
            "feature_flow": {
                "embedding_dim": int(train_emb.shape[1]) if train_emb.ndim == 2 else 0,
                "header_feature_count": int(train_headers.shape[1]),
                "fused_feature_count": int(train_fused.shape[1]) if train_fused.ndim == 2 else 0,
                "selected_feature_count": int(x_train.shape[1]) if x_train.ndim == 2 else 0,
            },
            "vectorizer_params": {
                "embedding_size": int(vector_cfg["embedding_size"]),
                "window": int(vector_cfg["window"]),
                "min_count": int(vector_cfg["min_count"]),
                "sg": int(vector_cfg["sg"]),
                "epochs": int(vector_cfg["epochs"]),
                "weighted_pooling": bool(vector_cfg["weighted_pooling"]),
                "temporal_decay": float(vector_cfg.get("temporal_decay", 0.35)),
                "structure_strength": float(vector_cfg.get("structure_strength", 0.25)),
                "structure_ngram": int(vector_cfg.get("structure_ngram", 2)),
            },
            "fusion_params": {"header_scale": float(fusion_cfg["header_scale"])},
            "feature_selection_params": {
                "variance_threshold": float(selector_cfg["variance_threshold"]),
                "top_k_mi": int(selector_cfg["top_k_mi"]),
                "class_conditional_weight": float(selector_cfg.get("class_conditional_weight", 0.5)),
                "mi_weight": float(selector_cfg.get("mi_weight", 0.5)),
            },
            "logistic_regression_params": {
                "penalties": list(model_cfg["penalties"]),
                "c_values": [float(v) for v in model_cfg["c_values"]],
                "class_weight": model_cfg["class_weight"],
                "max_iter": int(model_cfg["max_iter"]),
                "decision_threshold": float(model_cfg["threshold"]),
                "ensemble_top_n": int(model_cfg.get("ensemble_top_n", 2)),
                "ensemble_temperature": float(model_cfg.get("ensemble_temperature", 8.0)),
                "requested_cv": int(requested_cv),
                "actual_cv": int(actual_cv),
                "min_class_count": int(min_class_count),
                "best_params": best_params,
            },
            "train_label_distribution": label_dist,
        },
    }


def _frame_fingerprint(df: pd.DataFrame, header_prefix: str) -> str:
    cols = ["text", "label"] + sorted([c for c in df.columns if c.startswith(header_prefix) or c.startswith("source_")])
    canonical = df.reindex(columns=cols, fill_value="").fillna("").astype(str)
    payload = "\n".join("|".join(row) for row in canonical.to_numpy().tolist())
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _build_reproducibility_record(
    *,
    cfg: Dict[str, Any],
    bundle: Any,
    data_result: Any,
    train_clean: Any,
    test_clean: Any,
) -> Dict[str, Any]:
    data_cfg = cfg["data"]
    header_prefix = str(data_cfg.get("header_prefix", "header_"))
    return {
        "dataset": {
            "source": data_result.source,
            "total_samples": int(len(data_result.data)),
            "standardized_data_path": data_result.standardized_path,
            "standardized_stats_path": data_result.stats_path,
        },
        "preprocess": dict(cfg["preprocess"]),
        "split_strategy": {
            "test_size": float(data_cfg.get("test_size", 0.2)),
            "valid_size": float(data_cfg.get("valid_size", 0.1)),
            "random_state": int(data_cfg.get("random_state", 42)),
            "train_count": int(len(bundle.train)),
            "valid_count": int(len(bundle.valid)),
            "test_count": int(len(bundle.test)),
            "train_label_distribution": {str(k): int(v) for k, v in bundle.train["label"].value_counts().to_dict().items()},
            "valid_label_distribution": {str(k): int(v) for k, v in bundle.valid["label"].value_counts().to_dict().items()},
            "test_label_distribution": {str(k): int(v) for k, v in bundle.test["label"].value_counts().to_dict().items()},
        },
        "fingerprint": {
            "all_data_sha256": _frame_fingerprint(data_result.data, header_prefix),
            "train_sha256": _frame_fingerprint(bundle.train, header_prefix),
            "test_sha256": _frame_fingerprint(bundle.test, header_prefix),
            "clean_train_sha256": hashlib.sha256("\n".join(train_clean).encode("utf-8")).hexdigest(),
            "clean_test_sha256": hashlib.sha256("\n".join(test_clean).encode("utf-8")).hexdigest(),
        },
    }


def _build_selected_feature_names(embedding_dim: int, header_cols: list[str], selector: FeatureSelector) -> list[str]:
    base_names = [f"emb_{idx}" for idx in range(int(max(0, embedding_dim)))] + [f"header::{name}" for name in header_cols]
    if not base_names:
        return []
    var_indices = selector.var_selector.get_support(indices=True)
    if selector.selected_indices is None:
        final_indices = var_indices
    else:
        final_indices = var_indices[selector.selected_indices] if selector.selected_indices.size else np.asarray([], dtype=int)
    out: list[str] = []
    for idx in final_indices.tolist():
        idx_int = int(idx)
        out.append(base_names[idx_int] if 0 <= idx_int < len(base_names) else f"feature_{idx_int}")
    return out


def _detect_camouflage_type(text: str) -> str:
    content = str(text).lower()
    if re.search(r"\b(cl1ck|fr33|n0w|v3rify|0ffer)\b|[\d]+[a-z]+|[a-z]+[\d]+", content):
        return "字符替换伪装"
    if re.search(r"urgent|immediately|立即|马上|限时|紧急|最后机会", content):
        return "紧迫诱导伪装"
    if re.search(r"prize|free|trial|voucher|gift|奖励|中奖|优惠|领取", content):
        return "利益诱导伪装"
    if re.search(r"verify|account|security|invoice|银行|账户|验证|发票", content):
        return "身份冒充伪装"
    return "常规文本"


def _extract_camouflage_signals(text: str) -> list[str]:
    signals: list[str] = []
    content = str(text).lower()
    if re.search(r"\b(cl1ck|fr33|n0w|v3rify|0ffer)\b|[\d]+[a-z]+|[a-z]+[\d]+", content):
        signals.append("存在数字/字符替换模式")
    if re.search(r"urgent|immediately|立即|马上|限时|紧急|最后机会", content):
        signals.append("存在紧迫催促词")
    if re.search(r"prize|free|trial|voucher|gift|奖励|中奖|优惠|领取", content):
        signals.append("存在利益诱导词")
    if re.search(r"verify|account|security|invoice|银行|账户|验证|发票", content):
        signals.append("存在身份/安全话术")
    return signals


def _build_dataset_heatmap_frame(
    *,
    full_df: pd.DataFrame,
    train_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> pd.DataFrame:
    if "source_id" in full_df.columns and int(full_df["source_id"].nunique()) > 1:
        group_col = "source_id"
        grouped = full_df.groupby(group_col)
        summary = grouped.apply(
            lambda frame: pd.Series(
                {
                    "samples": float(len(frame)),
                    "spam_ratio": float(frame["label"].mean()),
                    "avg_text_len": float(frame["text"].fillna("").astype(str).str.len().mean()),
                    "header_missing_ratio": float(frame.filter(regex=r"^header_").isna().mean().mean())
                    if len(frame.filter(regex=r"^header_").columns) > 0
                    else 0.0,
                }
            )
        )
    else:
        rows = {
            "train": train_df,
            "valid": valid_df,
            "test": test_df,
        }
        items = []
        for split, frame in rows.items():
            if frame.empty:
                continue
            header_rate = float(frame.filter(regex=r"^header_").isna().mean().mean()) if len(frame.filter(regex=r"^header_").columns) > 0 else 0.0
            items.append(
                {
                    "group": split,
                    "samples": float(len(frame)),
                    "spam_ratio": float(frame["label"].mean()),
                    "avg_text_len": float(frame["text"].fillna("").astype(str).str.len().mean()),
                    "header_missing_ratio": header_rate,
                }
            )
        summary = pd.DataFrame(items).set_index("group") if items else pd.DataFrame()
    if summary.empty:
        return pd.DataFrame()
    summary["samples"] = summary["samples"] / max(float(summary["samples"].max()), 1.0)
    summary["avg_text_len"] = summary["avg_text_len"] / max(float(summary["avg_text_len"].max()), 1.0)
    return summary


def _build_typical_case_analysis(
    *,
    x_test: np.ndarray,
    model: OptimizedLogisticRegression,
    feature_names: list[str],
    test_frame: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
) -> Dict[str, Any]:
    categories = {"TP": [], "FP": [], "FN": [], "TN": []}
    for idx in range(len(y_true)):
        t = int(y_true[idx])
        p = int(y_pred[idx])
        if t == 1 and p == 1:
            categories["TP"].append(idx)
        elif t == 0 and p == 1:
            categories["FP"].append(idx)
        elif t == 1 and p == 0:
            categories["FN"].append(idx)
        else:
            categories["TN"].append(idx)
    coef = None
    if model.model is not None and hasattr(model.model, "coef_"):
        coef = np.asarray(model.model.coef_[0], dtype=float)
    examples = []
    for label, indexes in categories.items():
        if not indexes:
            continue
        picked = sorted(indexes, key=lambda i: abs(float(y_prob[i]) - 0.5), reverse=True)[0]
        row = test_frame.iloc[picked]
        contributions = []
        if coef is not None and x_test.shape[1] == coef.shape[0] and feature_names:
            signed = x_test[picked] * coef
            top_idx = np.argsort(np.abs(signed))[::-1][:3]
            for fi in top_idx:
                fidx = int(fi)
                fname = feature_names[fidx] if fidx < len(feature_names) else f"feature_{fidx}"
                contributions.append({"feature": fname, "contribution": float(signed[fidx])})
        examples.append(
            {
                "case_type": label,
                "text_excerpt": str(row.get("text", ""))[:180],
                "true_label": int(y_true[picked]),
                "pred_label": int(y_pred[picked]),
                "spam_probability": float(y_prob[picked]),
                "camouflage_type": str(row.get("camouflage_type", "常规文本")),
                "camouflage_signals": _extract_camouflage_signals(str(row.get("text", ""))),
                "top_feature_contributions": contributions,
            }
        )
    return {
        "overall_accuracy": float(accuracy_score(y_true, y_pred)),
        "false_positive_count": int(len(categories["FP"])),
        "false_negative_count": int(len(categories["FN"])),
        "typical_cases": examples,
    }


def run_train_pipeline(config_path: str) -> Dict[str, Any]:
    cfg = load_config(config_path)
    data_cfg = cfg["data"]
    data_result = load_training_dataset(data_cfg)
    df = data_result.data
    bundle = split_dataset(
        df,
        test_size=float(data_cfg.get("test_size", 0.2)),
        valid_size=float(data_cfg.get("valid_size", 0.1)),
        random_state=int(data_cfg.get("random_state", 42)),
    )
    clean_cfg = CleanConfig(**cfg["preprocess"])
    train_clean = clean_corpus(bundle.train["text"].tolist(), clean_cfg)
    test_clean = clean_corpus(bundle.test["text"].tolist(), clean_cfg)
    train_texts, train_headers_raw = split_text_and_headers(bundle.train, data_cfg.get("header_prefix", "header_"))
    test_texts, test_headers_raw = split_text_and_headers(bundle.test, data_cfg.get("header_prefix", "header_"))
    train_headers = parse_header_features(train_headers_raw)
    test_headers = parse_header_features(test_headers_raw)
    header_cols = list(train_headers.columns)
    test_headers = fill_missing_headers(test_headers, header_cols)
    train_headers = fill_missing_headers(train_headers, header_cols)
    emb_cfg = EmbeddingConfig(**cfg["vectorizer"], random_state=int(data_cfg.get("random_state", 42)))
    extractor = EmbeddingExtractor(emb_cfg)
    train_emb = extractor.fit_transform(train_clean)
    test_emb = extractor.transform(test_clean)
    fusion = FeatureFusion(FusionConfig(**cfg["fusion"]))
    train_fused = fusion.fit_transform(train_emb, train_headers.to_numpy())
    test_fused = fusion.transform(test_emb, test_headers.to_numpy())
    selector = FeatureSelector(SelectorConfig(**cfg["feature_selection"]))
    x_train = selector.fit_transform(train_fused, bundle.train["label"].to_numpy())
    x_test = selector.transform(test_fused)
    min_class_count = int(bundle.train["label"].value_counts().min())
    model_cfg = cfg["model"].copy()
    requested_cv = int(model_cfg.get("cv", 3))
    model_cfg["cv"] = min(requested_cv, min_class_count) if min_class_count >= 2 else 0
    model = OptimizedLogisticRegression(LogRegConfig(**model_cfg))
    model.fit(x_train, bundle.train["label"].to_numpy())
    prob = model.predict_proba(x_test)
    threshold = float(cfg["model"]["threshold"])
    y_true = bundle.test["label"].to_numpy()
    y_pred = (prob >= threshold).astype(int)
    metrics = evaluate_binary(y_true, prob, threshold=threshold)
    report_dir = cfg["eval"]["output_dir"]
    save_metrics(metrics, report_dir, name="vector_lr")
    baseline_df = run_baselines(
        pd.Series(train_clean),
        bundle.train["label"].to_numpy(),
        pd.Series(test_clean),
        bundle.test["label"].to_numpy(),
        threshold=float(cfg["model"]["threshold"]),
    )
    baseline_path = Path(report_dir) / "baseline_compare.csv"
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_df.to_csv(baseline_path, index=False, encoding="utf-8-sig")
    figure_dir = cfg["visualization"]["figure_dir"]
    figure_info = {"confusion_matrix": plot_confusion(y_true, prob, threshold, figure_dir)}
    figure_info.update(plot_curves(y_true, prob, figure_dir))
    compare_df = pd.concat([pd.DataFrame([{"model": "vector_lr", **metrics}]), baseline_df], ignore_index=True)
    figure_info["model_compare"] = plot_model_comparison(compare_df, figure_dir)
    selected_feature_names = _build_selected_feature_names(train_emb.shape[1], header_cols, selector)
    model_coef = np.asarray(model.model.coef_[0], dtype=float).tolist() if model.model is not None and hasattr(model.model, "coef_") else []
    figure_info["feature_importance"] = plot_feature_importance(selected_feature_names, model_coef, figure_dir)
    heatmap_df = _build_dataset_heatmap_frame(full_df=df, train_df=bundle.train, valid_df=bundle.valid, test_df=bundle.test)
    figure_info["dataset_effect_heatmap"] = plot_dataset_heatmap(heatmap_df, figure_dir)
    test_analysis_df = bundle.test.copy()
    test_analysis_df["camouflage_type"] = [ _detect_camouflage_type(text) for text in test_analysis_df["text"].fillna("").astype(str).tolist() ]
    camo_acc_df = (
        test_analysis_df.assign(pred=y_pred)
        .groupby("camouflage_type")
        .apply(
            lambda frame: pd.Series(
                {
                    "support": int(len(frame)),
                    "accuracy": float((frame["pred"].to_numpy() == frame["label"].to_numpy()).mean()),
                    "precision": float(precision_score(frame["label"].to_numpy(), frame["pred"].to_numpy(), zero_division=0)),
                    "recall": float(recall_score(frame["label"].to_numpy(), frame["pred"].to_numpy(), zero_division=0)),
                }
            )
        )
        .reset_index()
        .sort_values(["support", "accuracy"], ascending=[False, False])
    )
    camouflage_acc_path = Path(report_dir) / "camouflage_type_accuracy.csv"
    camouflage_acc_path.write_text(camo_acc_df.to_csv(index=False), encoding="utf-8-sig")
    figure_info["camouflage_type_accuracy"] = plot_camouflage_accuracy(camo_acc_df, figure_dir)
    typical_case_report = _build_typical_case_analysis(
        x_test=x_test,
        model=model,
        feature_names=selected_feature_names,
        test_frame=test_analysis_df,
        y_true=y_true,
        y_pred=y_pred,
        y_prob=prob,
    )
    typical_case_path = Path(report_dir) / "typical_case_analysis.json"
    typical_case_path.write_text(json.dumps(typical_case_report, ensure_ascii=False, indent=2), encoding="utf-8")
    dataset_heatmap_data_path = Path(report_dir) / "dataset_heatmap_data.csv"
    heatmap_df.to_csv(dataset_heatmap_data_path, encoding="utf-8-sig")
    model_dir = Path(cfg["inference"]["model_dir"])
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact = {
        "clean_cfg": clean_cfg,
        "embedding_extractor": extractor,
        "fusion": fusion,
        "selector": selector,
        "model": model,
        "threshold": float(cfg["model"]["threshold"]),
        "header_cols": header_cols,
    }
    artifact_path = model_dir / "spam_detector.joblib"
    joblib.dump(artifact, artifact_path)
    train_label_dist = {str(k): int(v) for k, v in bundle.train["label"].value_counts().to_dict().items()}
    methodology_trace = _build_methodology_trace(
        cfg=cfg,
        train_emb=train_emb,
        train_headers=train_headers,
        train_fused=train_fused,
        x_train=x_train,
        label_dist=train_label_dist,
        requested_cv=requested_cv,
        actual_cv=int(model_cfg["cv"]),
        min_class_count=min_class_count,
        best_params=model.best_params,
    )
    methodology_trace_path = Path(report_dir) / "methodology_trace.json"
    methodology_trace_path.write_text(json.dumps(methodology_trace, ensure_ascii=False, indent=2), encoding="utf-8")
    reproducibility_record = _build_reproducibility_record(
        cfg=cfg,
        bundle=bundle,
        data_result=data_result,
        train_clean=train_clean,
        test_clean=test_clean,
    )
    reproducibility_path = Path(report_dir) / "reproducibility_record.json"
    reproducibility_path.write_text(json.dumps(reproducibility_record, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "metrics": metrics,
        "best_params": model.best_params,
        "artifact_path": str(artifact_path),
        "baseline_path": str(baseline_path),
        "camouflage_accuracy_path": str(camouflage_acc_path),
        "typical_case_analysis_path": str(typical_case_path),
        "dataset_heatmap_data_path": str(dataset_heatmap_data_path),
        "figures": figure_info,
        "data_source": data_result.source,
        "data_stats": data_result.stats,
        "standardized_data_path": data_result.standardized_path,
        "standardized_stats_path": data_result.stats_path,
        "methodology_trace": methodology_trace,
        "methodology_trace_path": str(methodology_trace_path),
        "reproducibility_record": reproducibility_record,
        "reproducibility_record_path": str(reproducibility_path),
    }
    summary_path = Path(report_dir) / "train_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
