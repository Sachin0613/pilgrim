from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.orm import ExceptionRow, ReconciliationRun, ImportBatch, WebhookEvent

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    run = db.execute(
        select(ReconciliationRun).order_by(ReconciliationRun.started_at.desc()).limit(1)
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(404, "No reconciliation run yet. POST /api/v1/reconciliation/run first.")

    open_count = db.execute(
        select(func.count()).select_from(ExceptionRow).where(ExceptionRow.status.in_(("open", "investigating")))
    ).scalar()

    by_type = dict(db.execute(
        select(ExceptionRow.issue_type, func.count())
        .where(ExceptionRow.status.in_(("open", "investigating")))
        .group_by(ExceptionRow.issue_type)
    ).all())

    by_status = dict(db.execute(
        select(ExceptionRow.status, func.count()).group_by(ExceptionRow.status)
    ).all())

    imports = db.execute(select(func.count()).select_from(ImportBatch)).scalar()
    webhooks = db.execute(select(func.count()).select_from(WebhookEvent)).scalar()
    webhooks_ok = db.execute(
        select(func.count()).select_from(WebhookEvent).where(WebhookEvent.processing_status == "processed")
    ).scalar()

    return {
        "run_id": run.id,
        "as_of": run.as_of.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "summary": run.summary,
        "open_exceptions": open_count,
        "exceptions_by_type": by_type,
        "exceptions_by_status": by_status,
        "import_batches": imports,
        "webhook_events": webhooks,
        "webhooks_processed": webhooks_ok,
    }


@router.get("/exceptions")
def exceptions_breakdown(db: Session = Depends(get_db)):
    rows = db.execute(
        select(
            ExceptionRow.issue_type,
            func.count().label("count"),
            func.coalesce(func.sum(ExceptionRow.amount_paise), 0).label("amount"),
        )
        .where(ExceptionRow.status.in_(("open", "investigating")))
        .group_by(ExceptionRow.issue_type)
        .order_by(func.sum(ExceptionRow.amount_paise).desc())
    ).all()
    return [
        {"issue_type": t, "count": c, "amount_paise": int(a),
         "amount": f"{int(a) // 100}.{int(a) % 100:02d}"}
        for t, c, a in rows
    ]


@router.get("/trends")
def trends(db: Session = Depends(get_db)):
    """Settlement credits by date (from bank statement import)."""
    from app.models.orm import BankTransaction
    rows = db.execute(
        select(BankTransaction.txn_date, func.coalesce(func.sum(BankTransaction.credit_paise), 0))
        .where(BankTransaction.credit_paise.isnot(None))
        .group_by(BankTransaction.txn_date)
        .order_by(BankTransaction.txn_date)
    ).all()
    return [{"date": d.isoformat(), "credit_paise": int(c)} for d, c in rows]
