"""Build canonical records from the database so the engine runs on DB state."""
from __future__ import annotations

from datetime import timezone, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))


def _ist(dt):
    """Normalise a DB timestamp to IST so date boundaries match the CSV path."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)

from app.models.orm import (
    Order, Payment, Refund, Chargeback, Settlement, CodRemittance, BankTransaction,
)


def canonical_from_db(db: Session) -> dict[str, list[dict]]:
    orders = [{
        "order_id": o.order_id, "placed_at": _ist(o.placed_at), "total_paise": o.total_paise,
        "payment_method": o.payment_method, "gateway": o.gateway or "",
        "financial_status": o.financial_status, "delivered_at": _ist(o.delivered_at),
    } for o in db.execute(select(Order)).scalars()]

    rp, cf = [], []
    for p in db.execute(select(Payment)).scalars():
        if p.gateway == "razorpay":
            rp.append({
                "id": p.payment_id, "order_receipt": p.order_ref,
                "amount_paise": p.amount_paise, "status": p.status,
                "fee_paise": p.fee_paise, "tax_paise": p.tax_paise,
                "created_at": _ist(p.occurred_at),
            })
        else:
            cf.append({
                "cf_payment_id": p.payment_id, "order_id": p.order_ref,
                "amount_paise": p.amount_paise, "status": p.status,
                "service_charge_paise": p.fee_paise, "service_tax_paise": p.tax_paise,
                "payment_time": _ist(p.occurred_at),
            })

    refunds = [{
        "refund_id": r.refund_id, "gateway": r.gateway, "order_id": r.order_ref,
        "payment_id": r.payment_ref, "amount_paise": r.amount_paise,
        "status": r.status, "created_at": _ist(r.occurred_at),
    } for r in db.execute(select(Refund)).scalars()]

    chargebacks = [{
        "dispute_id": c.dispute_id, "gateway": c.gateway, "payment_id": c.payment_ref,
        "amount_paise": c.amount_paise, "status": c.status, "opened_at": c.opened_at,
    } for c in db.execute(select(Chargeback)).scalars()]

    rset, cset = [], []
    for s in db.execute(select(Settlement)).scalars():
        if s.gateway == "razorpay":
            rset.append({
                "settlement_id": s.settlement_id, "type": s.transfer_type,
                "entity_id": s.entity_id, "amount_paise": s.amount_paise,
                "fee_paise": s.fee_paise, "tax_paise": s.tax_paise,
                "settled_on": s.settled_on, "utr": s.utr,
            })
        else:
            cset.append({
                "settlement_id": s.settlement_id, "transfer_type": s.transfer_type,
                "reference_id": s.entity_id, "amount_paise": s.amount_paise,
                "service_charge_paise": s.fee_paise, "service_tax_paise": s.tax_paise,
                "settlement_date": s.settled_on, "utr_no": s.utr,
            })

    cod = [{
        "courier": c.courier, "awb": c.awb, "order_id": c.order_ref,
        "collected_paise": c.collected_paise, "remitted_paise": c.remitted_paise,
        "remittance_ref": c.remittance_ref, "remittance_date": c.remittance_date,
    } for c in db.execute(select(CodRemittance)).scalars()]

    bank = [{
        "txn_date": b.txn_date, "narration": b.narration,
        "credit_paise": b.credit_paise, "debit_paise": b.debit_paise,
        "utr": b.utr, "remittance_ref": b.remittance_ref,
    } for b in db.execute(select(BankTransaction)).scalars()]

    return {
        "orders": orders, "rp_payments": rp, "cf_payments": cf,
        "refunds": refunds, "chargebacks": chargebacks,
        "rsettlements": rset, "csettlements": cset,
        "cod": cod, "bank": bank,
    }
