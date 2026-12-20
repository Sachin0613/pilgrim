from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.orm import ExceptionRow, BankTransaction, Settlement
from app.services.run_service import export_latest_csv

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


@router.get("/exceptions.csv")
def exceptions_csv(db: Session = Depends(get_db)):
    """The required output file, streamed with exactly five columns."""
    rows = db.execute(
        select(ExceptionRow).where(ExceptionRow.status.in_(("open", "investigating")))
    ).scalars().all()
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["issue_type", "order_id", "payment_id", "amount", "explanation"])
    for r in sorted(rows, key=lambda r: (r.issue_type, r.order_ref, r.payment_ref, r.amount_paise)):
        w.writerow([
            r.issue_type, r.order_ref, r.payment_ref,
            f"{r.amount_paise // 100}.{r.amount_paise % 100:02d}",
            " ".join(r.explanation.split()),
        ])
    return Response(
        content=buf.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=exceptions.csv"},
    )


@router.get("/settlements.csv")
def settlements_csv(db: Session = Depends(get_db)):
    rows = db.execute(select(Settlement).order_by(Settlement.settled_on)).scalars().all()
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["gateway", "settlement_id", "type", "entity_id", "amount", "fee", "tax", "settled_on", "utr"])
    for s in rows:
        w.writerow([
            s.gateway, s.settlement_id, s.transfer_type, s.entity_id,
            f"{s.amount_paise // 100}.{s.amount_paise % 100:02d}",
            f"{s.fee_paise // 100}.{s.fee_paise % 100:02d}",
            f"{s.tax_paise // 100}.{s.tax_paise % 100:02d}",
            s.settled_on.isoformat(), s.utr,
        ])
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=settlements.csv"})


@router.get("/bank.csv")
def bank_csv(db: Session = Depends(get_db)):
    rows = db.execute(select(BankTransaction).order_by(BankTransaction.txn_date)).scalars().all()
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["date", "narration", "credit", "debit"])
    for b in rows:
        def rs(v): return "" if v is None else f"{v // 100}.{v % 100:02d}"
        w.writerow([b.txn_date.isoformat(), b.narration, rs(b.credit_paise), rs(b.debit_paise)])
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bank.csv"})
