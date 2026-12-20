from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.orm import ExceptionRow, ExceptionNote, AuditLog

router = APIRouter(prefix="/api/v1/exceptions", tags=["exceptions"])


def _row(r: ExceptionRow) -> dict:
    return {
        "id": r.id, "issue_type": r.issue_type, "order_id": r.order_ref,
        "payment_id": r.payment_ref,
        "amount": f"{r.amount_paise // 100}.{r.amount_paise % 100:02d}",
        "amount_paise": r.amount_paise, "explanation": r.explanation,
        "status": r.status, "run_id": r.run_id,
        "created_at": r.created_at.isoformat(),
        "resolved_at": r.resolved_at.isoformat() if r.resolved_at else None,
    }


@router.get("")
def list_exceptions(
    db: Session = Depends(get_db),
    status: str | None = Query(None),
    issue_type: str | None = Query(None),
    q: str | None = Query(None, description="search order/payment id"),
    limit: int = Query(100, le=500),
    offset: int = Query(0, ge=0),
):
    stmt = select(ExceptionRow)
    if status:
        stmt = stmt.where(ExceptionRow.status == status)
    if issue_type:
        stmt = stmt.where(ExceptionRow.issue_type == issue_type)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(ExceptionRow.order_ref.like(like),
                              ExceptionRow.payment_ref.like(like)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar()
    rows = db.execute(
        stmt.order_by(ExceptionRow.amount_paise.desc()).limit(limit).offset(offset)
    ).scalars()
    return {"total": total, "items": [_row(r) for r in rows]}


@router.get("/{exception_id}")
def get_exception(exception_id: str, db: Session = Depends(get_db)):
    r = db.get(ExceptionRow, exception_id)
    if not r:
        raise HTTPException(404, "Exception not found")
    notes = db.execute(
        select(ExceptionNote).where(ExceptionNote.exception_id == exception_id)
        .order_by(ExceptionNote.created_at)
    ).scalars()
    out = _row(r)
    out["notes"] = [{"id": n.id, "author": n.author, "note": n.note,
                     "created_at": n.created_at.isoformat()} for n in notes]
    return out


@router.patch("/{exception_id}")
def update_exception(exception_id: str, body: dict, db: Session = Depends(get_db)):
    r = db.get(ExceptionRow, exception_id)
    if not r:
        raise HTTPException(404, "Exception not found")
    status = body.get("status")
    if status not in ("open", "investigating", "resolved", "closed"):
        raise HTTPException(400, "Invalid status")
    r.status = status
    r.resolved_at = datetime.now(timezone.utc) if status in ("resolved", "closed") else None
    db.add(AuditLog(action="exception.status", entity_type="exception",
                    entity_id=exception_id, metadata_={"status": status}))
    db.commit()
    return _row(r)


@router.post("/{exception_id}/notes")
def add_note(exception_id: str, body: dict, db: Session = Depends(get_db)):
    r = db.get(ExceptionRow, exception_id)
    if not r:
        raise HTTPException(404, "Exception not found")
    note = (body.get("note") or "").strip()
    if not note:
        raise HTTPException(400, "note is required")
    n = ExceptionNote(exception_id=exception_id,
                      author=body.get("author", "finance"), note=note)
    db.add(n)
    db.add(AuditLog(action="exception.note", entity_type="exception",
                    entity_id=exception_id))
    db.commit()
    return {"id": n.id, "note": note, "created_at": n.created_at.isoformat()}


@router.post("/{exception_id}/resolve")
def resolve(exception_id: str, db: Session = Depends(get_db)):
    return update_exception(exception_id, {"status": "resolved"}, db)
