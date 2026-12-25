"""Phase 0 entrypoint: ingest Hugging Face Zomato data into data/processed/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running without editable install: python scripts/ingest.py
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zomato_rec.config import DATA_PATH, HF_DATASET_ID  # noqa: E402
from zomato_rec.data.ingest import run_ingest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest Zomato HF dataset into a processed Parquet store."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"Output Parquet path (default: {DATA_PATH})",
    )
    parser.add_argument(
        "--dataset-id",
        type=str,
        default=HF_DATASET_ID,
        help=f"Hugging Face dataset id (default: {HF_DATASET_ID})",
    )
    args = parser.parse_args()

    try:
        run_ingest(output_path=args.output, dataset_id=args.dataset_id)
    except Exception as exc:  # noqa: BLE001 — CLI surface
        print(f"Ingest failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
