"""Orchestrates a full reconciliation run over a loaded Dataset."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .loader import Dataset
from .reconciliation import (
    DEFAULT_AS_OF,
    ExceptionRecord,
    reconcile_batches,
    reconcile_cod,
    reconcile_order_payment,
    reconcile_orphans,
    reconcile_refunds,
    reconcile_unsettled,
)

CSV_HEADERS = ["issue_type", "order_id", "payment_id", "amount", "explanation"]


@dataclass
class RunResult:
    exceptions: list[ExceptionRecord]
    as_of: date
    counts: dict[str, int] = field(default_factory=dict)
    totals: dict[str, int] = field(default_factory=dict)  # paise

    @property
    def total_exceptions(self) -> int:
        return len(self.exceptions)


def derive_as_of(ds: Dataset) -> date:
    """Derive the reconciliation cut-off from the data itself.

    Bank, settlement and remittance files run up to the same effective date,
    so the maximum date seen across them is the natural as-of. This keeps the
    engine correct when a different month of files is supplied — nothing about
    November 2026 is hardcoded.
    """
    candidates: list[date] = []
    for b in ds.records["bank"]:
        if b["txn_date"]:
            candidates.append(b["txn_date"])
    for r in ds.records["rsettlements"]:
        candidates.append(r["settled_on"])
    for r in ds.records["csettlements"]:
        candidates.append(r["settlement_date"])
    for c in ds.records["cod"]:
        candidates.append(c["remittance_date"])
    return max(candidates) if candidates else DEFAULT_AS_OF


def run_reconciliation(ds: Dataset, as_of: date | None = None) -> RunResult:
    if as_of is None:
        as_of = derive_as_of(ds)
    exceptions: list[ExceptionRecord] = []

    for o in ds.order_views:
        exceptions.extend(reconcile_order_payment(o, as_of))
    exceptions.extend(reconcile_refunds(ds.refunds))
    exceptions.extend(reconcile_cod(ds.cod_views, as_of))
    exceptions.extend(reconcile_batches(ds.batches, as_of))
    exceptions.extend(reconcile_unsettled(ds.unsettled, as_of))
    exceptions.extend(reconcile_orphans(ds.orphans))

    # deterministic ordering for stable exports
    exceptions.sort(key=lambda e: (e.issue_type, e.order_id, e.payment_id, e.amount_paise, e.explanation))

    counts: dict[str, int] = {}
    totals: dict[str, int] = {}
    for e in exceptions:
        counts[e.issue_type] = counts.get(e.issue_type, 0) + 1
        totals[e.issue_type] = totals.get(e.issue_type, 0) + e.amount_paise

    return RunResult(exceptions=exceptions, as_of=as_of, counts=counts, totals=totals)


def export_exceptions_csv(result: RunResult, output_path: str | Path) -> Path:
    """Write output/exceptions.csv with exactly the required columns."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CSV_HEADERS)
        for e in result.exceptions:
            w.writerow([e.issue_type, e.order_id, e.payment_id, e.amount_rupees, e.explanation])
    return path
