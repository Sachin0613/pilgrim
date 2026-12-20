from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import get_settings
from app.models.orm import WebhookEvent
from app.services.webhook_service import verify_signature, process_event

router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])


@router.post("/payments")
async def receive(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    sig = request.headers.get("X-Signature")
    event_id = request.headers.get("X-Event-Id")
    secret = get_settings().webhook_secret

    if not verify_signature(secret, raw, sig):
        # never trust an unverifiable webhook: no state change at all
        raise HTTPException(status_code=401, detail="invalid signature")

    try:
        result = process_event(db, raw, event_id)
    except Exception:
        raise HTTPException(status_code=400, detail="malformed payload")

    # duplicates are acknowledged (2xx) so the sender stops retrying
    return result


@router.get("/events")
def list_events(db: Session = Depends(get_db), limit: int = 50):
    rows = db.execute(
        select(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(limit)
    ).scalars()
    return [{
        "id": r.id, "event_id": r.event_id, "event_type": r.event_type,
        "gateway": r.gateway, "payment_id": r.payment_ref, "order_id": r.order_ref,
        "refund_id": r.refund_ref,
        "amount": f"{(r.amount_paise or 0) // 100}.{(r.amount_paise or 0) % 100:02d}",
        "signature_valid": r.signature_valid,
        "processing_status": r.processing_status,
        "error_message": r.error_message,
        "received_at": r.received_at.isoformat(),
        "processed_at": r.processed_at.isoformat() if r.processed_at else None,
    } for r in rows]
