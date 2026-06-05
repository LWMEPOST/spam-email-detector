import unittest

import pandas as pd

from src.preprocess.header_parser import parse_header_features
from src.preprocess.text_cleaner import CleanConfig, clean_text


class TestPreprocess(unittest.TestCase):
    def test_clean_text_normalize(self):
        cfg = CleanConfig(min_token_len=2, max_text_len=100)
        txt = "Fr33!!! cl1ck   n0w!!! https://abc.com"
        out = clean_text(txt, cfg)
        self.assertIn("free", out)
        self.assertIn("click", out)
        self.assertIn("urltoken", out)

    def test_clean_text_chinese_tokenize_and_normalize(self):
        cfg = CleanConfig(min_token_len=2, max_text_len=100, cjk_ngram=2)
        txt = "【紧急通知】免费领红包１２３，点击链接https://a.cn"
        out = clean_text(txt, cfg)
        self.assertIn("紧急", out)
        self.assertIn("免费", out)
        self.assertIn("红包", out)
        self.assertIn("numtoken", out)
        self.assertIn("urltoken", out)

    def test_parse_header_features(self):
        df = pd.DataFrame(
            {
                "header_from_domain": ["winner-fast.biz", "company.com"],
                "header_subject_len": [40, 22],
                "header_reply_mismatch": [1, 0],
                "header_hour": [1, 10],
            }
        )
        out = parse_header_features(df)
        self.assertGreater(out["hdr_domain_risk"].iloc[0], out["hdr_domain_risk"].iloc[1])
        self.assertEqual(out.shape[0], 2)


if __name__ == "__main__":
    unittest.main()
