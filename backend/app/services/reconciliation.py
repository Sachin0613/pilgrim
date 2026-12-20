"""Deterministic reconciliation engine for ReconcileIQ.

Every rule here is pure and testable: it takes plain data and returns
exception records. No database, no I/O — financial correctness first.

All money is integer paise. Never floats.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Iterable

# ---------------------------------------------------------------- exceptions


@dataclass(frozen=True)
class ExceptionRecord:
    issue_type: str
    order_id: str
    payment_id: str
    amount_paise: int
    explanation: str

    @property
    def amount_rupees(self) -> str:
        r, p = divmod(self.amount_paise, 100)
        return f"{r}.{p:02d}"


# Reconciliation as-of date: settlement/remittance/bank files run to this date.
DEFAULT_AS_OF = date(2026, 12, 9)
COD_REMITTANCE_DAYS = 10  # couriers remit within 10 days of delivery
SETTLEMENT_OVERDUE_DAYS = 3  # gateways settle T+1/T+2; >3 days is overdue


# ---------------------------------------------------------------- helpers


def rupees_to_paise(value) -> int:
    """Exact rupees (str/int/Decimal/float-as-string) -> integer paise."""
    from decimal import Decimal, ROUND_HALF_UP

    d = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(d * 100)


# ---------------------------------------------------------------- rules


@dataclass
class OrderView:
    """Normalised view of one store order plus its gateway evidence."""

    order_id: str
    total_paise: int
    payment_method: str  # prepaid | cod | none
    gateway: str
    financial_status: str
    created_at: datetime
    delivered_at: datetime | None
    # captured payments (successful only), each: (payment_id, amount_paise, gateway, captured_at)
    captures: list[tuple[str, int, str, datetime]] = field(default_factory=list)
    # failed attempts: (payment_id, amount_paise, gateway)
    failed: list[tuple[str, int, str]] = field(default_factory=list)
    # payments evidenced only by a settlement batch (CSV month-boundary gap)
    settled_only: list[tuple[str, int]] = field(default_factory=list)  # (settlement entity id, net paise)
    # processed refunds: (refund_id, payment_id, amount_paise)
    refunds: list[tuple[str, str, int]] = field(default_factory=list)


def reconcile_order_payment(o: OrderView, as_of: date = DEFAULT_AS_OF) -> list[ExceptionRecord]:
    """Stage 1: did the customer actually pay for the order?"""
    out: list[ExceptionRecord] = []
    if o.total_paise < 0:
        raise ValueError("Order amount cannot be negative")
    if any(a < 0 for _, a, _, _ in o.captures) or any(a < 0 for _, a, _ in o.failed):
        raise ValueError("Payment amounts cannot be negative")
    if o.payment_method != "prepaid":
        return out

    captured_total = sum(a for _, a, _, _ in o.captures)
    settled_total = sum(a for _, a in o.settled_only)
    evidence_total = captured_total + settled_total

    # Refunds of duplicate charges reduce what the customer owes us only if we
    # treat them as reversing the extra charge; for order-vs-payment matching
    # we compare gross collected vs order total.
    if evidence_total == o.total_paise:
        return out

    # --- duplicate charges: more than one successful capture for one order
    if len(o.captures) > 1 and captured_total > o.total_paise:
        refunded = sum(a for _, _, a in o.refunds)
        if captured_total - refunded > o.total_paise:
            # one extra charge not returned to the customer
            excess = captured_total - refunded - o.total_paise
            # identify the extra capture (the one not covered by a refund)
            extra_id = _extra_capture_id(o)
            out.append(ExceptionRecord(
                issue_type="DUPLICATE_PAYMENT",
                order_id=o.order_id,
                payment_id=extra_id,
                amount_paise=excess,
                explanation=(
                    f"The order was charged {len(o.captures)} times successfully and "
                    f"the extra charge of ₹{excess / 100:.2f} was never refunded."
                ),
            ))
        # fully reversed duplicates are resolved — not an exception
        return out

    if evidence_total == 0:
        if o.failed:
            # store says paid, gateway only has failed attempts
            pid, amt, gw = o.failed[0]
            out.append(ExceptionRecord(
                issue_type="PAID_BUT_FAILED",
                order_id=o.order_id,
                payment_id=pid,
                amount_paise=o.total_paise,
                explanation=(
                    f"The store marks this order paid but the {gw} payment "
                    f"of ₹{amt / 100:.2f} failed, so no money was received."
                ),
            ))
        else:
            out.append(ExceptionRecord(
                issue_type="MISSING_PAYMENT",
                order_id=o.order_id,
                payment_id="",
                amount_paise=o.total_paise,
                explanation=(
                    f"The store marks this order paid but no payment or "
                    f"settlement evidence of ₹{o.total_paise / 100:.2f} exists."
                ),
            ))
        return out

    if evidence_total < o.total_paise:
        short = o.total_paise - evidence_total
        pid = o.captures[0][0] if o.captures else (o.settled_only[0][0] if o.settled_only else "")
        out.append(ExceptionRecord(
            issue_type="PAYMENT_AMOUNT_MISMATCH",
            order_id=o.order_id,
            payment_id=pid,
            amount_paise=short,
            explanation=(
                f"Only ₹{evidence_total / 100:.2f} was captured against an order "
                f"value of ₹{o.total_paise / 100:.2f}, leaving ₹{short / 100:.2f} unpaid."
            ),
        ))
        return out

    # evidence_total > total with single capture or settled-only mismatch
    if len(o.captures) <= 1:
        excess = evidence_total - o.total_paise
        pid = o.captures[0][0] if o.captures else (o.settled_only[0][0] if o.settled_only else "")
        out.append(ExceptionRecord(
            issue_type="PAYMENT_AMOUNT_MISMATCH",
            order_id=o.order_id,
            payment_id=pid,
            amount_paise=excess,
            explanation=(
                f"Captured ₹{evidence_total / 100:.2f} against an order value of "
                f"₹{o.total_paise / 100:.2f}; ₹{excess / 100:.2f} more than expected."
            ),
        ))
    return out


def _extra_capture_id(o: OrderView) -> str:
    """Payment id of the capture not covered by a refund, else the last one."""
    refunded_pids = {pid for _, pid, _ in o.refunds}
    for pid, _, _, _ in reversed(o.captures):
        if pid not in refunded_pids:
            # if refunds consumed the first capture, the extra is the last
            pass
    # simplest deterministic choice: the latest capture whose id is not refunded
    for pid, _, _, _ in reversed(o.captures):
        if pid not in refunded_pids:
            return pid
    return o.captures[-1][0] if o.captures else ""


# ------------------------------------------------------- refund exceptions


@dataclass
class RefundView:
    refund_id: str
    order_id: str
    payment_id: str
    gateway: str
    amount_paise: int
    status: str
    created_at: datetime


def reconcile_refunds(refunds: Iterable[RefundView]) -> list[ExceptionRecord]:
    """Stage 2: every refund must have reached the customer."""
    out: list[ExceptionRecord] = []
    for r in refunds:
        if r.status == "failed":
            out.append(ExceptionRecord(
                issue_type="REFUND_FAILED",
                order_id=r.order_id,
                payment_id=r.payment_id,
                amount_paise=r.amount_paise,
                explanation=(
                    f"The gateway reported that the refund of ₹{r.amount_paise / 100:.2f} "
                    f"to the customer failed, so the money was never returned."
                ),
            ))
    return out


# ------------------------------------------------------- COD exceptions


@dataclass
class CodView:
    order_id: str
    awb: str
    total_paise: int
    delivered_at: datetime | None
    collected_paise: int | None = None   # None => no remittance row at all
    remitted_paise: int = 0
    remittance_ref: str = ""
    remittance_date: date | None = None


def reconcile_cod(views: Iterable[CodView], as_of: date = DEFAULT_AS_OF) -> list[ExceptionRecord]:
    """Stage 3: courier collected cash must be remitted within 10 days."""
    out: list[ExceptionRecord] = []
    for c in views:
        if c.delivered_at is None:
            continue  # not delivered — nothing due yet
        due = (c.delivered_at + timedelta(days=COD_REMITTANCE_DAYS)).date()
        if c.collected_paise is None:
            # delivered but no remittance row whatsoever
            if due < as_of:
                out.append(ExceptionRecord(
                    issue_type="COD_MISSING_REMITTANCE",
                    order_id=c.order_id,
                    payment_id="",
                    amount_paise=c.total_paise,
                    explanation=(
                        f"The COD order was delivered on {c.delivered_at.date()} and the "
                        f"courier has not remitted ₹{c.total_paise / 100:.2f} within the "
                        f"10-day window."
                    ),
                ))
            continue
        if c.remitted_paise < c.collected_paise:
            short = c.collected_paise - c.remitted_paise
            out.append(ExceptionRecord(
                issue_type="COD_SHORT_REMITTANCE",
                order_id=c.order_id,
                payment_id=c.awb,
                amount_paise=short,
                explanation=(
                    f"The courier collected ₹{c.collected_paise / 100:.2f} but remitted "
                    f"₹{c.remitted_paise / 100:.2f},  ₹{short / 100:.2f} short."
                ),
            ))
    return out


# ----------------------------------------------- settlement / bank stage


@dataclass
class BatchView:
    settlement_id: str
    gateway: str
    utr: str
    net_paise: int
    settled_on: date
    bank_credit_paise: int | None = None  # None => no matching bank credit


def reconcile_batches(batches: Iterable[BatchView], as_of: date = DEFAULT_AS_OF) -> list[ExceptionRecord]:
    """Stage 4: settlement batch must reach the bank at the expected net."""
    out: list[ExceptionRecord] = []
    for b in batches:
        if b.bank_credit_paise is None:
            if b.settled_on < as_of:  # not yet credited and past due
                out.append(ExceptionRecord(
                    issue_type="BANK_CREDIT_MISSING",
                    order_id="",
                    payment_id=b.settlement_id,
                    amount_paise=abs(b.net_paise),
                    explanation=(
                        f"Settlement {b.settlement_id} ({b.utr}) of ₹{abs(b.net_paise) / 100:.2f} "
                        f"was due on {b.settled_on} but no matching bank credit exists."
                    ),
                ))
        elif b.bank_credit_paise != b.net_paise:
            diff = b.net_paise - b.bank_credit_paise
            if diff > 0:
                out.append(ExceptionRecord(
                    issue_type="BANK_CREDIT_SHORT",
                    order_id="",
                    payment_id=b.settlement_id,
                    amount_paise=diff,
                    explanation=(
                        f"The bank credited ₹{b.bank_credit_paise / 100:.2f} against settlement "
                        f"{b.settlement_id} of ₹{b.net_paise / 100:.2f}, "
                        f"₹{diff / 100:.2f} short."
                    ),
                ))
            else:
                out.append(ExceptionRecord(
                    issue_type="BANK_CREDIT_EXCESS",
                    order_id="",
                    payment_id=b.settlement_id,
                    amount_paise=-diff,
                    explanation=(
                        f"The bank credited ₹{b.bank_credit_paise / 100:.2f} against settlement "
                        f"{b.settlement_id} of ₹{b.net_paise / 100:.2f}, "
                        f"₹{-diff / 100:.2f} more than expected."
                    ),
                ))
    return out


@dataclass
class UnsettledPaymentView:
    payment_id: str
    order_id: str
    amount_paise: int
    captured_at: datetime
    is_orphan: bool = False


def reconcile_unsettled(
    views: Iterable[UnsettledPaymentView], as_of: date = DEFAULT_AS_OF
) -> list[ExceptionRecord]:
    """Stage 5: captured money must appear in a settlement batch eventually."""
    out: list[ExceptionRecord] = []
    for v in views:
        overdue_from = v.captured_at + timedelta(days=SETTLEMENT_OVERDUE_DAYS)
        if overdue_from.date() >= as_of:
            continue  # still within the settlement cycle -> in transit
        if v.is_orphan:
            continue  # orphan handled by its own rule
        out.append(ExceptionRecord(
            issue_type="SETTLEMENT_MISSING",
            order_id=v.order_id,
            payment_id=v.payment_id,
            amount_paise=v.amount_paise,
            explanation=(
                f"Payment {v.payment_id} of ₹{v.amount_paise / 100:.2f} was captured on "
                f"{v.captured_at.date()} but never appears in any settlement batch."
            ),
        ))
    return out


@dataclass
class OrphanPaymentView:
    payment_id: str
    reference: str  # store order id passed to gateway
    amount_paise: int


def reconcile_orphans(views: Iterable[OrphanPaymentView]) -> list[ExceptionRecord]:
    """Stage 6: money received without a matching store order."""
    out: list[ExceptionRecord] = []
    for v in views:
        out.append(ExceptionRecord(
            issue_type="ORPHAN_PAYMENT",
            order_id="",
            payment_id=v.payment_id,
            amount_paise=v.amount_paise,
            explanation=(
                f"Payment {v.payment_id} of ₹{v.amount_paise / 100:.2f} references order "
                f"{v.reference}, which does not exist in the store orders export."
            ),
        ))
    return out
