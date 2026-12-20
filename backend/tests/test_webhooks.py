"""Webhook verification, idempotency and out-of-order safety."""
import hashlib
import hmac
import json

from app.services.webhook_service import verify_signature, process_event

SECRET = "test-secret"


def _sign(body: bytes, secret: str = SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _evt(event_id="evt_1", type="payment.captured", **data):
    payload = {
        "id": event_id, "type": type, "created_at": "2026-11-15T10:00:00+05:30",
        "data": {"gateway": "razorpay", "payment_id": "pay_T1",
                 "order_id": "PG_T1", "amount": 999.0, **data},
    }
    return json.dumps(payload, separators=(",", ":")).encode()


def test_valid_signature():
    body = _evt()
    assert verify_signature(SECRET, body, _sign(body)) is True


def test_invalid_signature_rejected():
    body = _evt()
    assert verify_signature(SECRET, body, _sign(body, "wrong")) is False
    assert verify_signature(SECRET, body, None) is False
    assert verify_signature(SECRET, body, "") is False


def test_tampered_body_rejected():
    body = _evt()
    sig = _sign(body)
    tampered = body.replace(b"999.0", b"99999.0")
    assert verify_signature(SECRET, tampered, sig) is False


def test_process_and_duplicate(db):
    db.rollback()
    body = _evt(event_id="evt_wh_1")
    r1 = process_event(db, body, "evt_wh_1")
    assert r1["status"] == "processed"
    r2 = process_event(db, body, "evt_wh_1")
    assert r2["status"] == "duplicate"
    # exactly one event row, one payment row
    from sqlalchemy import select, func
    from app.models.orm import WebhookEvent, Payment
    n_ev = db.execute(select(func.count()).select_from(WebhookEvent)
                      .where(WebhookEvent.event_id == "evt_wh_1")).scalar()
    n_pay = db.execute(select(func.count()).select_from(Payment)
                       .where(Payment.payment_id == "pay_T1")).scalar()
    assert n_ev == 1 and n_pay == 1
    # cleanup
    db.query(Payment).filter(Payment.payment_id == "pay_T1").delete()
    db.query(WebhookEvent).filter(WebhookEvent.event_id == "evt_wh_1").delete()
    db.commit()


def test_late_failure_never_downgrades_capture(db):
    db.rollback()
    body_captured = _evt(event_id="evt_wh_2", type="payment.captured")
    body_failed = _evt(event_id="evt_wh_3", type="payment.failed")
    process_event(db, body_captured, "evt_wh_2")
    process_event(db, body_failed, "evt_wh_3")   # arrives late / out of order
    from sqlalchemy import select
    from app.models.orm import Payment
    row = db.execute(select(Payment).where(Payment.payment_id == "pay_T1")).scalar_one()
    assert row.status == "captured"   # capture wins; no downgrade
    # cleanup
    db.delete(row)
    from app.models.orm import WebhookEvent
    for eid in ("evt_wh_2", "evt_wh_3"):
        ev = db.execute(select(WebhookEvent).where(WebhookEvent.event_id == eid)).scalar_one_or_none()
        if ev:
            db.delete(ev)
    db.commit()


def test_refund_processed_is_terminal(db):
    db.rollback()
    p = _evt(event_id="evt_wh_4", type="refund.processed", refund_id="rfnd_T1", amount=100.0)
    f = _evt(event_id="evt_wh_5", type="refund.failed", refund_id="rfnd_T1", amount=100.0)
    process_event(db, p, "evt_wh_4")
    process_event(db, f, "evt_wh_5")   # late failure must not undo
    from sqlalchemy import select
    from app.models.orm import Refund, WebhookEvent
    row = db.execute(select(Refund).where(Refund.refund_id == "rfnd_T1")).scalar_one()
    assert row.status == "processed"
    db.delete(row)
    for eid in ("evt_wh_4", "evt_wh_5"):
        ev = db.execute(select(WebhookEvent).where(WebhookEvent.event_id == eid)).scalar_one_or_none()
        if ev:
            db.delete(ev)
    db.commit()


def test_endpoint_rejects_bad_signature(db):
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    body = _evt(event_id="evt_wh_ep1")
    resp = client.post(
        "/api/v1/webhooks/payments", content=body,
        headers={"Content-Type": "application/json",
                 "X-Event-Id": "evt_wh_ep1",
                 "X-Signature": _sign(body, "bad")},
    )
    assert resp.status_code == 401
    # and a good one succeeds
    resp2 = client.post(
        "/api/v1/webhooks/payments", content=body,
        headers={"Content-Type": "application/json",
                 "X-Event-Id": "evt_wh_ep1",
                 "X-Signature": _sign(body)},
    )
    assert resp2.status_code == 200
    assert resp2.json()["status"] in ("processed", "duplicate")
    # cleanup
    from sqlalchemy import select
    from app.models.orm import WebhookEvent, Payment
    ev = db.execute(select(WebhookEvent).where(WebhookEvent.event_id == "evt_wh_ep1")).scalar_one_or_none()
    if ev:
        db.delete(ev)
    pay = db.execute(select(Payment).where(Payment.payment_id == "pay_T1")).scalar_one_or_none()
    if pay:
        db.delete(pay)
    db.commit()
