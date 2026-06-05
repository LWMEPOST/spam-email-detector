import unittest

import numpy as np

from src.features.embeddings import EmbeddingConfig, EmbeddingExtractor
from src.features.feature_selector import FeatureSelector, SelectorConfig
from src.features.fusion import FeatureFusion, FusionConfig


class TestFeatures(unittest.TestCase):
    def test_embedding_shape(self):
        corpus = ["free money now", "team sync schedule", "claim bonus now"]
        extractor = EmbeddingExtractor(
            EmbeddingConfig(
                embedding_size=16,
                epochs=5,
                min_count=1,
                temporal_decay=0.4,
                structure_strength=0.3,
                structure_ngram=2,
            )
        )
        emb = extractor.fit_transform(corpus)
        self.assertEqual(emb.shape, (3, 16))

    def test_fusion_and_selector(self):
        x_text = np.random.randn(8, 10)
        x_head = np.random.randn(8, 3)
        y = np.array([1, 0, 1, 0, 1, 0, 1, 0])
        fusion = FeatureFusion(FusionConfig(header_scale=1.0))
        merged = fusion.fit_transform(x_text, x_head)
        selector = FeatureSelector(
            SelectorConfig(variance_threshold=0.0, top_k_mi=6, class_conditional_weight=0.6, mi_weight=0.4)
        )
        x_sel = selector.fit_transform(merged, y)
        self.assertEqual(x_sel.shape[0], 8)
        self.assertLessEqual(x_sel.shape[1], 6)
        self.assertIsNotNone(selector.selected_indices)


if __name__ == "__main__":
    unittest.main()
