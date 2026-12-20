"""Signed webhook ingestion: verify HMAC-SHA256 over the RAW body, deduplicate
by X-Event-Id / event id, apply idempotent state changes, tolerate disorder."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.orm import WebhookEvent, Payment, Refund, AuditLog


def verify_signature(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def process_event(db: Session, raw_body: bytes, event_id_header: str | None) -> dict:
    """Returns {'status': 'duplicate'|'processed'|'forged_rejected', ...}."""
    payload = json.loads(raw_body)
    event_id = event_id_header or payload.get("id")
    if not event_id:
        return {"status": "rejected", "reason": "missing event id"}

    existing = db.execute(
        select(WebhookEvent).where(WebhookEvent.event_id == event_id)
    ).scalar_one_or_none()
    if existing:
        return {"status": "duplicate", "event_id": event_id,
                "processing_status": existing.processing_status}

    data = payload.get("data", {}) or {}
    event_type = payload.get("type", "")
    gateway = data.get("gateway")
    payment_id = str(data.get("payment_id") or "")
    order_id = str(data.get("order_id") or "")
    refund_id = str(data.get("refund_id") or "")
    amount = data.get("amount")
    amount_paise = int(round(float(amount) * 100)) if amount is not None else None

    ev = WebhookEvent(
        event_id=event_id, event_type=event_type, gateway=gateway,
        payment_ref=payment_id or None, order_ref=order_id or None,
        refund_ref=refund_id or None, amount_paise=amount_paise,
        payload=payload, signature_valid=True, processing_status="processing",
    )
    db.add(ev)
    db.flush()

    try:
        _apply(db, event_type, gateway, payment_id, order_id, refund_id, amount_paise)
        ev.processing_status = "processed"
        ev.processed_at = datetime.now(timezone.utc)
        db.add(AuditLog(action="webhook.processed", entity_type="webhook_event",
                        entity_id=event_id, metadata_={"type": event_type}))
        db.commit()
        return {"status": "processed", "event_id": event_id}
    except Exception as exc:  # keep the event for retry
        db.rollback()
        ev.processing_status = "failed"
        ev.error_message = str(exc)[:500]
        db.add(ev)
        db.commit()
        return {"status": "failed", "event_id": event_id, "error": str(exc)[:200]}


def _apply(db: Session, event_type: str, gateway: str | None, payment_id: str,
           order_id: str, refund_id: str, amount_paise: int | None) -> None:
    """Idempotent, order-independent state application.

    Rules:
    - payment.captured: create payment row, or upgrade failed -> captured.
      A captured payment is never downgraded by a late payment.failed.
    - payment.failed: only insert if no row exists (never downgrade capture).
    - refund.processed / refund.failed: upsert by refund_id; a processed state
      wins over failed if the same refund event arrives twice out of order.
    """
    if event_type in ("payment.captured", "payment.failed") and payment_id:
        row = db.execute(
            select(Payment).where(Payment.gateway == gateway, Payment.payment_id == payment_id)
        ).scalar_one_or_none()
        new_status = "captured" if event_type == "payment.captured" else "failed"
        if row is None:
            db.add(Payment(
                gateway=gateway or "unknown", payment_id=payment_id,
                order_ref=order_id, amount_paise=amount_paise or 0,
                status=new_status, method="webhook",
                occurred_at=datetime.now(timezone.utc),
            ))
        elif row.status != "captured":  # never downgrade a capture
            row.status = new_status
            if amount_paise:
                row.amount_paise = amount_paise
        return

    if event_type in ("refund.processed", "refund.failed") and refund_id:
        row = db.execute(
            select(Refund).where(Refund.refund_id == refund_id)
        ).scalar_one_or_none()
        new_status = "processed" if event_type == "refund.processed" else "failed"
        if row is None:
            db.add(Refund(
                refund_id=refund_id, gateway=gateway or "unknown",
                order_ref=order_id, payment_ref=payment_id,
                amount_paise=amount_paise or 0, status=new_status,
                occurred_at=datetime.now(timezone.utc),
            ))
        elif not (row.status == "processed" and new_status == "failed"):
            # processed is terminal: a late failed event cannot undo it
            row.status = new_status
        return
