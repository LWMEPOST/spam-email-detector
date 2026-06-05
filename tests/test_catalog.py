import unittest

from src.data.catalog import load_spam_dataset_catalog, summarize_license_availability


class TestCatalog(unittest.TestCase):
    def test_load_catalog(self):
        records = load_spam_dataset_catalog("configs/spam_dataset_catalog.json")
        self.assertGreaterEqual(len(records), 5)
        self.assertTrue(any(r.license_field_available for r in records))
        self.assertTrue(any(not r.license_field_available for r in records))

    def test_summary(self):
        records = load_spam_dataset_catalog("configs/spam_dataset_catalog.json")
        summary = summarize_license_availability(records)
        self.assertEqual(summary["total"], len(records))
        self.assertEqual(summary["available"] + summary["unavailable"], len(records))


if __name__ == "__main__":
    unittest.main()
