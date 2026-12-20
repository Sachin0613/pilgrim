"""CSV import into Postgres. Idempotent: re-importing the same file for the
same type is a no-op (file hash), and rows upsert on natural keys."""
from __future__ import annotations

import hashlib
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import (
    ImportBatch, Order, Payment, Refund, Chargeback, Settlement,
    CodRemittance, BankTransaction,
)
from .loader import canonical_from_csv, _read_csv

IST = timezone(timedelta(hours=5, minutes=30))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _p(value) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1")))


def import_data_dir(db: Session, data_dir: str | Path) -> list[dict]:
    """Import every challenge CSV. Returns per-file stats."""
    d = Path(data_dir)
    stats = []

    plan = [
        ("orders", "store_orders.csv", _import_orders),
        ("razorpay_payments", "razorpay_payments.csv", _import_rp),
        ("cashfree_payments", "cashfree_payments.csv", _import_cf),
        ("refunds", "refunds.csv", _import_refunds),
        ("chargebacks", "chargebacks.csv", _import_chargebacks),
        ("razorpay_settlements", "razorpay_settlements.csv", _import_rset),
        ("cashfree_settlements", "cashfree_settlements.csv", _import_cset),
        ("cod_remittances", "cod_remittances.csv", _import_cod),
        ("bank_statement", "bank_statement.csv", _import_bank),
    ]
    for file_type, fname, fn in plan:
        path = d / fname
        if not path.exists():
            stats.append({"file_type": file_type, "status": "missing"})
            continue
        file_hash = _sha256(path)
        existing = db.execute(
            select(ImportBatch).where(
                ImportBatch.file_type == file_type, ImportBatch.file_hash == file_hash
            )
        ).scalar_one_or_none()
        if existing:
            stats.append({
                "file_type": file_type, "status": "already_imported",
                "batch_id": existing.id, "rows": existing.processed_rows,
            })
            continue

        batch = ImportBatch(file_name=fname, file_type=file_type, file_hash=file_hash,
                            status="processing")
        db.add(batch)
        db.flush()

        rows = _read_csv(path)
        processed, rejected = fn(db, rows, batch)
        batch.total_rows = len(rows)
        batch.processed_rows = processed
        batch.rejected_rows = rejected
        batch.status = "completed"
        db.add(batch)
        stats.append({"file_type": file_type, "status": "imported",
                      "batch_id": batch.id, "rows": processed, "rejected": rejected})

    db.commit()
    return stats


def _import_orders(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Order(
                import_batch_id=batch.id,
                order_id=r["order_id"],
                placed_at=datetime.fromisoformat(r["created_at"]),
                customer_email=r["customer_email"],
                subtotal_paise=_p(r["subtotal"]),
                discount_paise=_p(r["discount"]),
                shipping_paise=_p(r["shipping"]),
                total_paise=_p(r["total"]),
                payment_method=r["payment_method"],
                gateway=r["gateway"] or None,
                financial_status=r["financial_status"],
                fulfillment_status=r["fulfillment_status"],
                delivery_status=r["delivery_status"],
                delivered_at=datetime.fromisoformat(r["delivered_at"]) if r["delivered_at"] else None,
                tags=r["tags"] or None,
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_rp(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Payment(
                import_batch_id=batch.id, gateway="razorpay", payment_id=r["id"],
                order_ref=r["order_receipt"], amount_paise=int(r["amount"]),
                status=r["status"], method=r["method"],
                fee_paise=int(r["fee"]), tax_paise=int(r["tax"]),
                occurred_at=datetime.fromtimestamp(int(r["created_at"]), tz=timezone.utc),
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_cf(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Payment(
                import_batch_id=batch.id, gateway="cashfree", payment_id=r["cf_payment_id"],
                order_ref=r["order_id"], amount_paise=_p(r["payment_amount"]),
                status=r["payment_status"], method=r["payment_group"],
                fee_paise=_p(r["service_charge"]), tax_paise=_p(r["service_tax"]),
                occurred_at=datetime.strptime(r["payment_time"], "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST),
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_refunds(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Refund(
                import_batch_id=batch.id, refund_id=r["refund_id"], gateway=r["gateway"],
                order_ref=r["order_id"], payment_ref=r["payment_id"],
                amount_paise=_p(r["amount"]), status=r["status"],
                occurred_at=datetime.fromisoformat(r["created_at"]),
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_chargebacks(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Chargeback(
                import_batch_id=batch.id, dispute_id=r["dispute_id"], gateway=r["gateway"],
                payment_ref=r["payment_id"], amount_paise=_p(r["amount"]),
                reason=r["reason"], status=r["status"],
                opened_at=date.fromisoformat(r["opened_at"]),
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_rset(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Settlement(
                import_batch_id=batch.id, gateway="razorpay",
                settlement_id=r["settlement_id"], transfer_type=r["type"],
                entity_id=r["entity_id"], amount_paise=int(r["amount"]),
                fee_paise=int(r["fee"]), tax_paise=int(r["tax"]),
                settled_on=date.fromisoformat(r["settled_on"]), utr=r["utr"],
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_cset(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(Settlement(
                import_batch_id=batch.id, gateway="cashfree",
                settlement_id=r["settlement_id"], transfer_type=r["transfer_type"],
                entity_id=r["reference_id"], amount_paise=_p(r["amount"]),
                fee_paise=_p(r["service_charge"]), tax_paise=_p(r["service_tax"]),
                settled_on=datetime.strptime(r["settlement_date"], "%d/%m/%Y").date(),
                utr=r["utr_no"],
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_cod(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            db.merge(CodRemittance(
                import_batch_id=batch.id, courier=r["courier"], awb=r["awb"],
                order_ref=r["order_id"], collected_paise=_p(r["cod_collected"]),
                remitted_paise=_p(r["remitted_amount"]), remittance_ref=r["remittance_ref"],
                remittance_date=date.fromisoformat(r["remittance_date"]),
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad


def _import_bank(db: Session, rows: list[dict], batch: ImportBatch) -> tuple[int, int]:
    ok = bad = 0
    for r in rows:
        try:
            narration = r["narration"]
            utr = narration.split("/")[1] if narration.startswith("NEFT/") else None
            rem = narration.split("/")[1] if narration.startswith("IMPS/") else None
            db.merge(BankTransaction(
                import_batch_id=batch.id,
                txn_date=datetime.strptime(r["date"], "%d-%b-%Y").date(),
                narration=narration,
                credit_paise=_p(r["credit"]) if r["credit"].strip() else None,
                debit_paise=_p(r["debit"]) if r["debit"].strip() else None,
                balance_paise=_p(r["balance"]) if r["balance"].strip() else None,
                utr=utr, remittance_ref=rem,
            ))
            ok += 1
        except Exception:
            bad += 1
    db.flush()
    return ok, bad
