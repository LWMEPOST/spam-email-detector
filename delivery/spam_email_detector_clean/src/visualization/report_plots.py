from __future__ import annotations

from pathlib import Path
from typing import Dict, Sequence

import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import PrecisionRecallDisplay, RocCurveDisplay, confusion_matrix


def _set_plot_fonts() -> None:
    preferred_fonts = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "PingFang SC",
        "WenQuanYi Zen Hei",
        "Arial Unicode MS",
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = [name for name in preferred_fonts if name in available]
    if chosen:
        plt.rcParams["font.sans-serif"] = chosen + ["DejaVu Sans"]
    else:
        plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def plot_confusion(y_true: np.ndarray, y_prob: np.ndarray, threshold: float, output_dir: str) -> str:
    _set_plot_fonts()
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_dir / "confusion_matrix.png"
    plt.figure(figsize=(5, 4))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", xticklabels=["正常邮件", "垃圾邮件"], yticklabels=["正常邮件", "垃圾邮件"])
    plt.xlabel("预测类别")
    plt.ylabel("真实类别")
    plt.tight_layout()
    plt.savefig(fig_path, dpi=150)
    plt.close()
    return str(fig_path)


def plot_curves(y_true: np.ndarray, y_prob: np.ndarray, output_dir: str) -> Dict[str, str]:
    _set_plot_fonts()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    roc_path = out_dir / "roc_curve.png"
    pr_path = out_dir / "pr_curve.png"
    plt.figure(figsize=(5, 4))
    RocCurveDisplay.from_predictions(y_true, y_prob)
    plt.tight_layout()
    plt.savefig(roc_path, dpi=150)
    plt.close()
    plt.figure(figsize=(5, 4))
    pr_display = PrecisionRecallDisplay.from_predictions(y_true, y_prob)
    pr_display.ax_.set_xlabel("召回率")
    pr_display.ax_.set_ylabel("精确率")
    pr_display.ax_.set_title("PR曲线")
    if pr_display.line_ is not None:
        pr_display.line_.set_label("词向量+逻辑回归")
        pr_display.ax_.legend(loc="best")
    plt.tight_layout()
    plt.savefig(pr_path, dpi=150)
    plt.close()
    return {"roc_curve": str(roc_path), "pr_curve": str(pr_path)}


def plot_model_comparison(compare_df: pd.DataFrame, output_dir: str) -> str:
    _set_plot_fonts()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_dir / "model_comparison.png"
    pivot = compare_df.set_index("model")[["recall", "precision", "f1"]]
    pivot = pivot.rename(
        index={
            "vector_lr": "词向量+逻辑回归",
            "tfidf_lr": "TF-IDF+逻辑回归",
            "multinomial_nb": "多项式朴素贝叶斯",
        },
        columns={"recall": "召回率", "precision": "精确率", "f1": "F1值"},
    )
    pivot.plot(kind="bar", figsize=(7, 4))
    plt.xlabel("模型")
    plt.ylabel("指标值")
    plt.ylim(0, 1.05)
    plt.tight_layout()
    plt.savefig(fig_path, dpi=150)
    plt.close()
    return str(fig_path)


def plot_feature_importance(feature_names: Sequence[str], importance_values: Sequence[float], output_dir: str, top_n: int = 20) -> str:
    _set_plot_fonts()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_dir / "feature_importance.png"
    if not feature_names or not importance_values:
        plt.figure(figsize=(6, 4))
        plt.text(0.5, 0.5, "暂无特征重要性数据", ha="center", va="center")
        plt.axis("off")
        plt.tight_layout()
        plt.savefig(fig_path, dpi=150)
        plt.close()
        return str(fig_path)
    frame = pd.DataFrame({"feature": list(feature_names), "importance": np.asarray(importance_values, dtype=float)})
    frame["abs_importance"] = frame["importance"].abs()
    top_frame = frame.sort_values("abs_importance", ascending=False).head(int(max(1, top_n))).iloc[::-1]
    plt.figure(figsize=(8, max(4, 0.32 * len(top_frame))))
    colors = ["#d62728" if v > 0 else "#1f77b4" for v in top_frame["importance"].tolist()]
    plt.barh(top_frame["feature"], top_frame["importance"], color=colors)
    plt.axvline(0.0, color="black", linewidth=1)
    plt.xlabel("系数")
    plt.ylabel("特征")
    plt.tight_layout()
    plt.savefig(fig_path, dpi=150)
    plt.close()
    return str(fig_path)


def plot_dataset_heatmap(effect_df: pd.DataFrame, output_dir: str) -> str:
    _set_plot_fonts()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_dir / "dataset_effect_heatmap.png"
    if effect_df.empty:
        plt.figure(figsize=(6, 4))
        plt.text(0.5, 0.5, "暂无数据集热力图数据", ha="center", va="center")
        plt.axis("off")
        plt.tight_layout()
        plt.savefig(fig_path, dpi=150)
        plt.close()
        return str(fig_path)
    shown = effect_df.copy()
    shown = shown.rename(
        index={"train": "训练集", "valid": "验证集", "test": "测试集"},
        columns={
            "samples": "样本占比",
            "spam_ratio": "垃圾邮件占比",
            "avg_text_len": "平均文本长度占比",
            "header_missing_ratio": "邮件头缺失率",
        },
    )
    plt.figure(figsize=(8, max(4, 0.5 * shown.shape[0])))
    sns.heatmap(shown, annot=True, fmt=".3f", cmap="YlOrRd", linewidths=0.5)
    plt.ylabel("数据分组")
    plt.tight_layout()
    plt.savefig(fig_path, dpi=150)
    plt.close()
    return str(fig_path)


def plot_camouflage_accuracy(camouflage_df: pd.DataFrame, output_dir: str) -> str:
    _set_plot_fonts()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_path = out_dir / "camouflage_type_accuracy.png"
    if camouflage_df.empty:
        plt.figure(figsize=(6, 4))
        plt.text(0.5, 0.5, "暂无伪装类型数据", ha="center", va="center")
        plt.axis("off")
        plt.tight_layout()
        plt.savefig(fig_path, dpi=150)
        plt.close()
        return str(fig_path)
    shown = camouflage_df.sort_values("accuracy", ascending=True)
    plt.figure(figsize=(8, max(4, 0.45 * shown.shape[0])))
    bars = plt.barh(shown["camouflage_type"], shown["accuracy"], color="#2ca02c")
    plt.xlim(0, 1.05)
    plt.xlabel("准确率")
    plt.ylabel("伪装类型")
    for bar, support in zip(bars, shown["support"].tolist()):
        plt.text(bar.get_width() + 0.01, bar.get_y() + bar.get_height() / 2, f"样本数={int(support)}", va="center", fontsize=9)
    plt.tight_layout()
    plt.savefig(fig_path, dpi=150)
    plt.close()
    return str(fig_path)
