"""Unit tests for the deterministic reconciliation rules."""
from datetime import date, datetime, timezone

from app.services.reconciliation import (
    OrderView, RefundView, CodView, BatchView, UnsettledPaymentView, OrphanPaymentView,
    reconcile_order_payment, reconcile_refunds, reconcile_cod, reconcile_batches,
    reconcile_unsettled, reconcile_orphans, rupees_to_paise,
)

D = date(2026, 12, 9)
TS = datetime(2026, 11, 10, tzinfo=timezone.utc)


def order(total, **kw):
    base = dict(
        order_id="PG1", total_paise=total, payment_method="prepaid",
        gateway="razorpay", financial_status="paid",
        created_at=TS, delivered_at=None,
    )
    base.update(kw)
    return OrderView(**base)


# ---------- money conversion ----------

def test_rupees_to_paise_exact():
    assert rupees_to_paise("999.99") == 99999
    assert rupees_to_paise("0.05") == 5
    assert rupees_to_paise(799.20) == 79920   # float edge: still exact via str()


# ---------- stage 1: order vs payment ----------

def test_exact_payment_matched():
    o = order(100000, captures=[("pay_1", 100000, "razorpay", TS)])
    assert reconcile_order_payment(o, D) == []


def test_missing_payment():
    o = order(100000)
    out = reconcile_order_payment(o, D)
    assert len(out) == 1
    assert out[0].issue_type == "MISSING_PAYMENT"
    assert out[0].amount_paise == 100000


def test_partial_payment():
    o = order(100000, captures=[("pay_1", 75000, "razorpay", TS)])
    out = reconcile_order_payment(o, D)
    assert len(out) == 1
    assert out[0].issue_type == "PAYMENT_AMOUNT_MISMATCH"
    assert out[0].amount_paise == 25000


def test_multiple_successful_payments_aggregate():
    o = order(100000, captures=[("pay_1", 40000, "razorpay", TS), ("pay_2", 60000, "razorpay", TS)])
    assert reconcile_order_payment(o, D) == []


def test_failed_only_is_paid_but_failed():
    o = order(100000, failed=[("pay_f", 100000, "razorpay")])
    out = reconcile_order_payment(o, D)
    assert len(out) == 1
    assert out[0].issue_type == "PAID_BUT_FAILED"
    assert out[0].payment_id == "pay_f"
    assert out[0].amount_paise == 100000


def test_failed_then_success_is_matched():
    o = order(100000, failed=[("pay_f", 100000, "razorpay")],
              captures=[("pay_1", 100000, "razorpay", TS)])
    assert reconcile_order_payment(o, D) == []


def test_duplicate_charge_flagged():
    o = order(150000, captures=[
        ("pay_a", 150000, "razorpay", TS),
        ("pay_b", 150000, "razorpay", TS),
    ])
    out = reconcile_order_payment(o, D)
    assert len(out) == 1
    assert out[0].issue_type == "DUPLICATE_PAYMENT"
    assert out[0].amount_paise == 150000
    assert out[0].payment_id == "pay_b"  # the extra charge


def test_duplicate_charge_refunded_is_clean():
    o = order(150000, captures=[
        ("pay_a", 150000, "razorpay", TS),
        ("pay_b", 150000, "razorpay", TS),
    ], refunds=[("rfnd_1", "pay_b", 150000)])
    assert reconcile_order_payment(o, D) == []


def test_split_payments_not_duplicate():
    o = order(150000, captures=[
        ("pay_a", 100000, "razorpay", TS),
        ("pay_b", 50000, "razorpay", TS),
    ])
    assert reconcile_order_payment(o, D) == []


def test_settlement_evidence_closes_missing_payment():
    # month-boundary: no payment row, but the money settled in a batch
    o = order(79920, settled_only=[("pay_boundary", 79920)])
    assert reconcile_order_payment(o, D) == []


def test_cod_orders_never_flagged_as_missing_payment():
    o = order(50000, payment_method="cod", financial_status="pending")
    assert reconcile_order_payment(o, D) == []


def test_zero_value_order_no_false_alert():
    o = order(0, payment_method="none")
    assert reconcile_order_payment(o, D) == []


def test_negative_amount_rejected():
    import pytest
    with pytest.raises(ValueError):
        reconcile_order_payment(order(-1, captures=[("p", 1, "razorpay", TS)]), D)


# ---------- stage 2: refunds ----------

def test_failed_refund_flagged():
    r = RefundView("rfnd_1", "PG1", "pay_1", "razorpay", 50000, "failed", TS)
    out = reconcile_refunds([r])
    assert len(out) == 1
    assert out[0].issue_type == "REFUND_FAILED"
    assert out[0].amount_paise == 50000


def test_processed_refund_clean():
    r = RefundView("rfnd_1", "PG1", "pay_1", "razorpay", 50000, "processed", TS)
    assert reconcile_refunds([r]) == []


# ---------- stage 3: COD ----------

def test_cod_matched():
    c = CodView("PG1", "AWB1", 100000, TS, collected_paise=100000,
                remitted_paise=100000, remittance_ref="R1", remittance_date=date(2026, 11, 10))
    assert reconcile_cod([c], D) == []


def test_cod_short():
    c = CodView("PG1", "AWB1", 100000, TS, collected_paise=100000,
                remitted_paise=90000, remittance_ref="R1", remittance_date=date(2026, 11, 10))
    out = reconcile_cod([c], D)
    assert len(out) == 1
    assert out[0].issue_type == "COD_SHORT_REMITTANCE"
    assert out[0].amount_paise == 10000
    assert out[0].payment_id == "AWB1"


def test_cod_missing_overdue_only():
    delivered_recent = datetime(2026, 12, 5, tzinfo=timezone.utc)  # due 15 Dec -> not overdue
    delivered_old = datetime(2026, 11, 1, tzinfo=timezone.utc)     # due 11 Nov -> overdue
    recent = CodView("PG_NEW", "", 50000, delivered_recent, collected_paise=None)
    old = CodView("PG_OLD", "", 50000, delivered_old, collected_paise=None)
    out = reconcile_cod([recent, old], D)
    assert len(out) == 1
    assert out[0].issue_type == "COD_MISSING_REMITTANCE"
    assert out[0].order_id == "PG_OLD"
    assert out[0].amount_paise == 50000


def test_cod_within_window_not_flagged():
    delivered = datetime(2026, 11, 30, tzinfo=timezone.utc)  # due 10 Dec, as-of 9 Dec
    c = CodView("PG1", "", 50000, delivered, collected_paise=None)
    assert reconcile_cod([c], D) == []


# ---------- stage 4: settlement vs bank ----------

def test_batch_matched():
    b = BatchView("setl_1", "razorpay", "UTR1", 1000000, date(2026, 11, 5), bank_credit_paise=1000000)
    assert reconcile_batches([b], D) == []


def test_batch_missing_credit():
    b = BatchView("setl_1", "razorpay", "UTR1", 1000000, date(2026, 11, 5), bank_credit_paise=None)
    out = reconcile_batches([b], D)
    assert len(out) == 1
    assert out[0].issue_type == "BANK_CREDIT_MISSING"
    assert out[0].payment_id == "setl_1"
    assert out[0].amount_paise == 1000000


def test_batch_short_credit():
    b = BatchView("setl_1", "cashfree", "UTR1", 2363304, date(2026, 11, 30), bank_credit_paise=2338304)
    out = reconcile_batches([b], D)
    assert len(out) == 1
    assert out[0].issue_type == "BANK_CREDIT_SHORT"
    assert out[0].amount_paise == 25000


def test_batch_excess_credit():
    b = BatchView("setl_1", "cashfree", "UTR1", 100000, date(2026, 11, 30), bank_credit_paise=105000)
    out = reconcile_batches([b], D)
    assert len(out) == 1
    assert out[0].issue_type == "BANK_CREDIT_EXCESS"
    assert out[0].amount_paise == 5000


def test_batch_not_yet_due_no_flag():
    b = BatchView("setl_1", "razorpay", "UTR1", 1000000, date(2026, 12, 9), bank_credit_paise=None)
    assert reconcile_batches([b], D) == []


# ---------- stage 5: unsettled captures ----------

def test_unsettled_overdue_flagged():
    v = UnsettledPaymentView("pay_1", "PG1", 79900, datetime(2026, 11, 2, tzinfo=timezone.utc))
    out = reconcile_unsettled([v], D)
    assert len(out) == 1
    assert out[0].issue_type == "SETTLEMENT_MISSING"


def test_unsettled_within_cycle_in_transit():
    v = UnsettledPaymentView("pay_1", "PG1", 79900, datetime(2026, 12, 8, tzinfo=timezone.utc))
    assert reconcile_unsettled([v], D) == []


def test_unsettled_orphan_not_double_flagged():
    v = UnsettledPaymentView("pay_1", "PG999", 79900, datetime(2026, 11, 2, tzinfo=timezone.utc),
                             is_orphan=True)
    assert reconcile_unsettled([v], D) == []


# ---------- stage 6: orphans ----------

def test_orphan_payment():
    v = OrphanPaymentView("pay_x", "PG999999", 64900)
    out = reconcile_orphans([v])
    assert len(out) == 1
    assert out[0].issue_type == "ORPHAN_PAYMENT"
    assert out[0].amount_paise == 64900
    assert out[0].order_id == ""
