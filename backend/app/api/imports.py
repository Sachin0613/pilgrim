from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import get_settings
from app.models.orm import ImportBatch
from app.services.importer import import_data_dir

router = APIRouter(prefix="/api/v1/imports", tags=["imports"])

ALLOWED = {
    "orders": "store_orders.csv",
    "razorpay_payments": "razorpay_payments.csv",
    "cashfree_payments": "cashfree_payments.csv",
    "refunds": "refunds.csv",
    "chargebacks": "chargebacks.csv",
    "razorpay_settlements": "razorpay_settlements.csv",
    "cashfree_settlements": "cashfree_settlements.csv",
    "cod_remittances": "cod_remittances.csv",
    "bank_statement": "bank_statement.csv",
}


@router.get("")
def list_batches(db: Session = Depends(get_db)):
    rows = db.execute(
        select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(50)
    ).scalars()
    return [{
        "id": b.id, "file_name": b.file_name, "file_type": b.file_type,
        "total_rows": b.total_rows, "processed_rows": b.processed_rows,
        "rejected_rows": b.rejected_rows, "status": b.status,
        "created_at": b.created_at.isoformat(),
    } for b in rows]


@router.post("/seed")
def seed(db: Session = Depends(get_db)):
    """Import the challenge data folder shipped with the repo."""
    stats = import_data_dir(db, get_settings().data_dir)
    return {"results": stats}


@router.post("/{file_type}")
async def upload(file_type: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    if file_type not in ALLOWED:
        raise HTTPException(400, f"Unknown file type. Allowed: {sorted(ALLOWED)}")
    import tempfile, pathlib
    suffix = pathlib.Path(ALLOWED[file_type]).suffix
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = pathlib.Path(tmp.name)
    try:
        from app.services.importer import _sha256, _read_csv
        import hashlib
        file_hash = hashlib.sha256(content).hexdigest()
        from sqlalchemy import select as _s
        existing = db.execute(
            _s(ImportBatch).where(ImportBatch.file_type == file_type,
                                  ImportBatch.file_hash == file_hash)
        ).scalar_one_or_none()
        if existing:
            return {"status": "already_imported", "batch_id": existing.id}
        # route single-file import through the matching importer
        from app.services import importer as imp
        fn = {
            "orders": imp._import_orders, "razorpay_payments": imp._import_rp,
            "cashfree_payments": imp._import_cf, "refunds": imp._import_refunds,
            "chargebacks": imp._import_chargebacks,
            "razorpay_settlements": imp._import_rset,
            "cashfree_settlements": imp._import_cset,
            "cod_remittances": imp._import_cod, "bank_statement": imp._import_bank,
        }[file_type]
        rows = _read_csv(tmp_path)
        batch = ImportBatch(file_name=file.filename or ALLOWED[file_type],
                            file_type=file_type, file_hash=file_hash, status="processing")
        db.add(batch); db.flush()
        processed, rejected = fn(db, rows, batch)
        batch.total_rows = len(rows); batch.processed_rows = processed
        batch.rejected_rows = rejected; batch.status = "completed"
        db.commit()
        return {"status": "imported", "batch_id": batch.id,
                "rows": processed, "rejected": rejected}
    finally:
        tmp_path.unlink(missing_ok=True)
