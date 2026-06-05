import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.data.loaders import build_standardized_dataset


class TestDataBuild(unittest.TestCase):
    def test_multi_source_mapping_and_stats(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source_a = root / "source_a.csv"
            source_b = root / "source_b.csv"
            pd.DataFrame(
                {
                    "content": ["buy now", "project update"],
                    "target": ["spam", "ham"],
                    "sender": ["promo.biz", "company.com"],
                    "subject_len_raw": [30, 12],
                }
            ).to_csv(source_a, index=False)
            pd.DataFrame(
                {
                    "text": ["free gift", "meeting minutes"],
                    "label": [1, 0],
                    "header_hour": [1, 10],
                }
            ).to_csv(source_b, index=False)
            output_csv = root / "standardized.csv"
            output_stats = root / "stats.json"
            cache_dir = root / "cache"
            merged, stats = build_standardized_dataset(
                sources=[
                    {
                        "id": "a",
                        "path": str(source_a),
                        "text_col": "content",
                        "label_col": "target",
                        "label_map": {"spam": 1, "ham": 0},
                        "header_mappings": {"sender": "from_domain", "subject_len_raw": "subject_len"},
                    },
                    {
                        "id": "b",
                        "path": str(source_b),
                    },
                ],
                output_csv_path=str(output_csv),
                output_stats_path=str(output_stats),
                cache_dir=str(cache_dir),
            )
            self.assertTrue(output_csv.exists())
            self.assertTrue(output_stats.exists())
            self.assertEqual(set(merged["label"].unique().tolist()), {0, 1})
            self.assertIn("header_from_domain", merged.columns)
            self.assertIn("header_subject_len", merged.columns)
            self.assertIn("header_hour", merged.columns)
            self.assertEqual(stats["total_samples"], 4)
            self.assertEqual(stats["source_distribution"]["a"], 2)
            self.assertEqual(stats["source_distribution"]["b"], 2)

    def test_download_cache(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            remote_csv = root / "remote.csv"
            pd.DataFrame(
                {
                    "text": ["promo offer", "status report"],
                    "label": [1, 0],
                }
            ).to_csv(remote_csv, index=False)
            output_csv = root / "out.csv"
            output_stats = root / "out.json"
            cache_dir = root / "cache"
            build_standardized_dataset(
                sources=[{"id": "remote_source", "download_url": remote_csv.as_uri()}],
                output_csv_path=str(output_csv),
                output_stats_path=str(output_stats),
                cache_dir=str(cache_dir),
            )
            remote_csv.unlink()
            second_output_csv = root / "out2.csv"
            second_output_stats = root / "out2.json"
            merged, _ = build_standardized_dataset(
                sources=[{"id": "remote_source", "download_url": remote_csv.as_uri()}],
                output_csv_path=str(second_output_csv),
                output_stats_path=str(second_output_stats),
                cache_dir=str(cache_dir),
            )
            self.assertEqual(len(merged), 2)
            self.assertTrue(second_output_csv.exists())
            self.assertTrue(second_output_stats.exists())

    def test_source_requires_path_or_download_url(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(ValueError):
                build_standardized_dataset(
                    sources=[{"id": "invalid_source"}],
                    output_csv_path=str(root / "out.csv"),
                    output_stats_path=str(root / "out.json"),
                    cache_dir=str(root / "cache"),
                )


if __name__ == "__main__":
    unittest.main()
