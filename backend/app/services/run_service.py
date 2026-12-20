"""Persist a reconciliation run: exceptions with fingerprints + summary."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.models.orm import ReconciliationRun, ExceptionRow, AuditLog
from .loader import Dataset
from .db_dataset import canonical_from_db
from .pipeline import run_reconciliation, export_exceptions_csv, derive_as_of
from .summary import build_summary
from .reconciliation import DEFAULT_AS_OF, ExceptionRecord


def fingerprint(e: ExceptionRecord) -> str:
    key = f"{e.issue_type}|{e.order_id}|{e.payment_id}|{e.amount_paise}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def execute_run(db: Session, data_dir: str | None = None) -> ReconciliationRun:
    if data_dir:
        ds = Dataset.from_csv(data_dir)
    else:
        ds = Dataset(canonical_from_db(db))

    as_of = derive_as_of(ds)
    run_result = run_reconciliation(ds, as_of)
    summary = build_summary(ds, run_result, as_of)

    run = ReconciliationRun(
        as_of=as_of,
        status="completed",
        completed_at=datetime.now(timezone.utc),
        total_exceptions=run_result.total_exceptions,
        summary={
            "expected_paise": summary.expected_paise,
            "received_paise": summary.received_paise,
            "in_transit_paise": summary.in_transit_paise,
            "fees_paise": summary.fees_paise,
            "explained_paise": summary.explained_paise,
            "unexplained_paise": summary.unexplained_paise,
            "balanced": summary.balanced,
            "counts": run_result.counts,
            "totals": run_result.totals,
            "order_value_paise": summary.order_value_paise,
            "cod_collected_paise": summary.cod_collected_paise,
            "processed_refunds_paise": summary.processed_refunds_paise,
            "dispute_deductions_paise": summary.dispute_deductions_paise,
            "bank_credits_paise": summary.bank_credits_paise,
            "cod_received_paise": summary.cod_received_paise,
        },
    )
    db.add(run)
    db.flush()

    # refresh open exceptions from this run (fingerprint-deduplicated)
    existing = {
        row.fingerprint: row
        for row in db.execute(select(ExceptionRow)).scalars()
    }
    seen = set()
    for e in run_result.exceptions:
        fp = fingerprint(e)
        seen.add(fp)
        if fp in existing:
            row = existing[fp]
            row.run_id = run.id
            row.explanation = e.explanation  # keep text in sync with rules
            if row.status == "resolved":
                # same problem found again -> reopen
                row.status = "open"
                row.resolved_at = None
        else:
            db.add(ExceptionRow(
                run_id=run.id, issue_type=e.issue_type, order_ref=e.order_id,
                payment_ref=e.payment_id, amount_paise=e.amount_paise,
                explanation=e.explanation, fingerprint=fp, status="open",
            ))

    # exceptions that disappeared (data corrected) -> close them
    for fp, row in existing.items():
        if fp not in seen and row.status in ("open", "investigating"):
            row.status = "closed"
            row.resolved_at = datetime.now(timezone.utc)

    db.add(AuditLog(action="reconciliation.run", entity_type="reconciliation_run",
                    entity_id=run.id,
                    metadata_={"exceptions": run_result.total_exceptions}))
    db.commit()
    db.refresh(run)
    return run


def export_latest_csv(db: Session, path: str) -> int:
    rows = db.execute(
        select(ExceptionRow).where(ExceptionRow.status.in_(("open", "investigating")))
    ).scalars().all()
    import csv
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["issue_type", "order_id", "payment_id", "amount", "explanation"])
        for r in sorted(rows, key=lambda r: (r.issue_type, r.order_ref, r.payment_ref, r.amount_paise)):
            w.writerow([
                r.issue_type, r.order_ref, r.payment_ref,
                f"{r.amount_paise // 100}.{r.amount_paise % 100:02d}",
                " ".join(r.explanation.split()),
            ])
    return len(rows)
