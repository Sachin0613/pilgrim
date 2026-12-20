from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import get_settings
from app.models.orm import ReconciliationRun, ExceptionRow
from app.services.run_service import execute_run

router = APIRouter(prefix="/api/v1/reconciliation", tags=["reconciliation"])


@router.post("/run")
def run(db: Session = Depends(get_db)):
    """Execute a full reconciliation against the database state."""
    run_row = execute_run(db, data_dir=None)
    return {
        "run_id": run_row.id,
        "status": run_row.status,
        "as_of": run_row.as_of.isoformat(),
        "total_exceptions": run_row.total_exceptions,
        "summary": run_row.summary,
    }


@router.post("/run/from-files")
def run_from_files(db: Session = Depends(get_db)):
    """Run directly against the repo's data/ folder (no import needed)."""
    run_row = execute_run(db, data_dir=get_settings().data_dir)
    return {
        "run_id": run_row.id,
        "status": run_row.status,
        "as_of": run_row.as_of.isoformat(),
        "total_exceptions": run_row.total_exceptions,
        "summary": run_row.summary,
    }


@router.get("/runs")
def list_runs(db: Session = Depends(get_db)):
    rows = db.execute(
        select(ReconciliationRun).order_by(ReconciliationRun.started_at.desc()).limit(20)
    ).scalars()
    return [{
        "id": r.id, "status": r.status, "as_of": r.as_of.isoformat(),
        "started_at": r.started_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "total_exceptions": r.total_exceptions,
        "balanced": (r.summary or {}).get("balanced"),
    } for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)):
    r = db.get(ReconciliationRun, run_id)
    if not r:
        raise HTTPException(404, "Run not found")
    return {
        "id": r.id, "status": r.status, "as_of": r.as_of.isoformat(),
        "started_at": r.started_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "total_exceptions": r.total_exceptions, "rules_version": r.rules_version,
        "summary": r.summary,
    }
