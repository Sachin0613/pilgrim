#!/usr/bin/env python3
"""Run the reconciliation engine over the challenge data and write output/exceptions.csv."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.loader import Dataset
from app.services.pipeline import run_reconciliation, export_exceptions_csv


def main():
    data_dir = ROOT / "data"
    out = ROOT / "output" / "exceptions.csv"
    ds = Dataset.from_csv(data_dir)
    result = run_reconciliation(ds)
    export_exceptions_csv(result, out)

    print(f"Exceptions: {result.total_exceptions}")
    for k in sorted(result.counts):
        print(f"  {k}: {result.counts[k]}  (₹{result.totals[k]/100:,.2f})")
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
