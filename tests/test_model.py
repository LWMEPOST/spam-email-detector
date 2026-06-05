import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.pipeline.infer_pipeline import load_infer_input, run_infer_pipeline
from src.pipeline.train_pipeline import run_train_pipeline


class TestModelPipeline(unittest.TestCase):
    def _build_config(self, root: Path) -> dict:
        return {
            "data": {
                "train_path": "",
                "test_path": "",
                "text_col": "text",
                "label_col": "label",
                "header_prefix": "header_",
                "test_size": 0.33,
                "valid_size": 0.1,
                "random_state": 42,
            },
            "preprocess": {"min_token_len": 2, "max_text_len": 10000, "normalize_repeated_chars": True},
            "vectorizer": {"embedding_size": 24, "window": 4, "min_count": 1, "sg": 1, "epochs": 5, "weighted_pooling": True},
            "feature_selection": {"variance_threshold": 0.0, "top_k_mi": 20},
            "fusion": {"header_scale": 1.0},
            "model": {
                "penalties": ["l1", "l2"],
                "c_values": [0.5, 1.0],
                "class_weight": "balanced",
                "max_iter": 500,
                "threshold": 0.35,
                "cv": 2,
                "ensemble_top_n": 2,
                "ensemble_temperature": 8.0,
            },
            "eval": {"output_dir": str(root / "reports"), "positive_label": 1},
            "inference": {"model_dir": str(root / "models"), "default_threshold": 0.35},
            "visualization": {"figure_dir": str(root / "figures")},
        }

    def test_train_and_infer(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = self._build_config(root)
            cfg_path = root / "config.yaml"
            cfg_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            summary = run_train_pipeline(str(cfg_path))
            self.assertIn("metrics", summary)
            self.assertTrue(Path(summary["artifact_path"]).exists())
            headers = pd.DataFrame(
                {
                    "header_from_domain": ["winner-fast.biz"],
                    "header_subject_len": [30],
                    "header_reply_mismatch": [1],
                    "header_hour": [2],
                }
            )
            out = run_infer_pipeline(summary["artifact_path"], ["cl1ck now for free deal"], headers=headers)
            self.assertEqual(len(out), 1)
            self.assertIn("spam_probability", out[0])

    def test_infer_without_headers_and_threshold_override(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = self._build_config(root)
            cfg_path = root / "config.yaml"
            cfg_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            summary = run_train_pipeline(str(cfg_path))
            out = run_infer_pipeline(summary["artifact_path"], ["special offer click now"], threshold=0.0)
            self.assertEqual(len(out), 1)
            self.assertEqual(out[0]["label"], 1)
            self.assertIn(out[0]["risk_level"], {"medium", "high"})

    def test_load_infer_input_csv_and_invalid_suffix(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            infer_csv = root / "infer.csv"
            infer_txt = root / "infer.txt"
            pd.DataFrame({"text": ["hello"], "header_hour": [10]}).to_csv(infer_csv, index=False)
            infer_txt.write_text("text=hello", encoding="utf-8")
            df = load_infer_input(str(infer_csv))
            self.assertEqual(df.shape[0], 1)
            with self.assertRaises(ValueError):
                load_infer_input(str(infer_txt))

    def test_train_with_standardized_sources(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source_a = root / "s1.csv"
            source_b = root / "s2.csv"
            pd.DataFrame(
                {
                    "msg": ["win cash now", "weekly report"],
                    "cls": ["spam", "ham"],
                    "from_raw": ["winner-fast.biz", "company.com"],
                    "hour_raw": [2, 11],
                }
            ).to_csv(source_a, index=False)
            pd.DataFrame(
                {
                    "text": ["discount deal", "team meeting"],
                    "label": [1, 0],
                    "header_subject_len": [33, 18],
                }
            ).to_csv(source_b, index=False)
            standardized_path = root / "prepared" / "train.csv"
            stats_path = root / "prepared" / "stats.json"
            config = {
                "data": {
                    "train_path": "",
                    "test_path": "",
                    "text_col": "text",
                    "label_col": "label",
                    "header_prefix": "header_",
                    "cache_dir": str(root / "cache"),
                    "standardized_path": str(standardized_path),
                    "stats_path": str(stats_path),
                    "force_download": False,
                    "sources": [
                        {
                            "id": "s1",
                            "path": str(source_a),
                            "text_col": "msg",
                            "label_col": "cls",
                            "label_map": {"spam": 1, "ham": 0},
                            "header_mappings": {"from_raw": "from_domain", "hour_raw": "hour"},
                        },
                        {
                            "id": "s2",
                            "path": str(source_b),
                        },
                    ],
                    "test_size": 0.5,
                    "valid_size": 0.1,
                    "random_state": 42,
                },
                "preprocess": {"min_token_len": 2, "max_text_len": 10000, "normalize_repeated_chars": True},
                "vectorizer": {"embedding_size": 16, "window": 3, "min_count": 1, "sg": 1, "epochs": 5, "weighted_pooling": True},
                "feature_selection": {"variance_threshold": 0.0, "top_k_mi": 10},
                "fusion": {"header_scale": 1.0},
                "model": {
                    "penalties": ["l1", "l2"],
                    "c_values": [0.5, 1.0],
                    "class_weight": "balanced",
                    "max_iter": 500,
                    "threshold": 0.35,
                    "cv": 2,
                    "ensemble_top_n": 2,
                    "ensemble_temperature": 8.0,
                },
                "eval": {"output_dir": str(root / "reports"), "positive_label": 1},
                "inference": {"model_dir": str(root / "models"), "default_threshold": 0.35},
                "visualization": {"figure_dir": str(root / "figures")},
            }
            cfg_path = root / "config2.yaml"
            cfg_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            summary = run_train_pipeline(str(cfg_path))
            self.assertEqual(summary["data_source"], "unified_sources")
            self.assertTrue(Path(summary["standardized_data_path"]).exists())
            self.assertTrue(Path(summary["standardized_stats_path"]).exists())
            self.assertTrue(Path(summary["reproducibility_record_path"]).exists())
            stats = json.loads(Path(summary["standardized_stats_path"]).read_text(encoding="utf-8"))
            self.assertEqual(stats["total_samples"], 4)
            self.assertEqual(stats["label_distribution"]["0"], 2)
            self.assertEqual(stats["label_distribution"]["1"], 2)

    def test_train_with_public_and_custom_sources(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            public_csv = root / "public.csv"
            custom_csv = root / "custom_zh.csv"
            pd.DataFrame(
                {
                    "text": ["free voucher now", "weekly summary"],
                    "label": [1, 0],
                }
            ).to_csv(public_csv, index=False)
            pd.DataFrame(
                {
                    "短信内容": ["限时优惠点击领取", "会议纪要已发送"],
                    "类别": ["spam", "ham"],
                    "发件域名": ["promo.cn", "corp.cn"],
                }
            ).to_csv(custom_csv, index=False)
            config = self._build_config(root)
            config["data"].update(
                {
                    "sources": [],
                    "public_sources": [{"id": "public_set", "path": str(public_csv), "language": "en"}],
                    "custom_sources": [
                        {
                            "id": "custom_cn",
                            "path": str(custom_csv),
                            "text_col": "短信内容",
                            "label_col": "类别",
                            "label_map": {"spam": 1, "ham": 0},
                            "header_mappings": {"发件域名": "from_domain"},
                        }
                    ],
                    "standardized_path": str(root / "unified" / "train.csv"),
                    "stats_path": str(root / "unified" / "stats.json"),
                }
            )
            cfg_path = root / "config_unified.yaml"
            cfg_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            summary = run_train_pipeline(str(cfg_path))
            self.assertEqual(summary["data_source"], "unified_sources")
            data_stats = summary["data_stats"]
            self.assertEqual(data_stats["source_type_distribution"]["public"], 2)
            self.assertEqual(data_stats["source_type_distribution"]["custom"], 2)
            self.assertEqual(data_stats["language_distribution"]["zh"], 2)


if __name__ == "__main__":
    unittest.main()
