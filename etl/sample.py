"""Stream the raw monthly CSVs and keep every row for a hash-selected share of users.

Sampling whole users keeps each user's sessions and cross-month history intact.
Usage: python etl/sample.py "data/archive (1)/2019-Oct.csv" "data/archive (1)/2019-Nov.csv"
"""
import sys
import zlib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "events.csv"
SAMPLE_PERCENT = 1
CHUNK_ROWS = 2_000_000


def in_sample(user_id: str) -> bool:
    """Deterministic user-level selection: the same user is always in or out."""
    return zlib.crc32(user_id.encode()) % 100 < SAMPLE_PERCENT


def main(paths: list[str]) -> None:
    if not paths:
        sys.exit("Pass one or more raw CSV paths.")

    rows_read = 0
    rows_kept = 0
    OUTPUT_PATH.unlink(missing_ok=True)

    for path in paths:
        for chunk in pd.read_csv(path, chunksize=CHUNK_ROWS, dtype=str, keep_default_na=False):
            rows_read += len(chunk)
            sampled = chunk[chunk["user_id"].map(in_sample)]
            rows_kept += len(sampled)
            sampled.to_csv(OUTPUT_PATH, mode="a", header=not OUTPUT_PATH.exists(), index=False)
        print(f"{path}: read so far {rows_read:,}, kept {rows_kept:,}", flush=True)

    print(f"Done. Wrote {rows_kept:,} of {rows_read:,} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main(sys.argv[1:])
