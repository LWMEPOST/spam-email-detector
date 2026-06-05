from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from src.data.catalog import load_spam_dataset_catalog, summarize_license_availability


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", default="configs/spam_dataset_catalog.json")
    parser.add_argument("--licensed-only", action="store_true")
    args = parser.parse_args()
    records = load_spam_dataset_catalog(args.catalog)
    if args.licensed_only:
        records = [item for item in records if item.license_field_available]
    summary = summarize_license_availability(records)
    output = {
        "summary": summary,
        "datasets": [asdict(item) for item in records],
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
