"""Financial summary with the tie-out equation the reviewers check:

    expected = received + in_transit + gateway_fees + explained_exceptions

Every component is computed independently from evidence — the explained line
is built from identified exceptions, never as a plug figure.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .loader import Dataset
from .reconciliation import DEFAULT_AS_OF
from .pipeline import RunResult


@dataclass
class FinancialSummary:
    expected_paise: int
    received_paise: int
    in_transit_paise: int
    fees_paise: int
    explained_paise: int
    unexplained_paise: int
    balanced: bool
    # extras for the dashboard
    order_value_paise: int
    cod_collected_paise: int
    processed_refunds_paise: int
    dispute_deductions_paise: int
    duplicate_reversals_paise: int
    bank_credits_paise: int
    cod_received_paise: int
    exception_by_type: dict[str, int]


def build_summary(ds: Dataset, run: RunResult, as_of: date | None = None) -> FinancialSummary:
    if as_of is None:
        from .pipeline import derive_as_of
        as_of = derive_as_of(ds)
    # ---------------- expected (money that should convert to cash) ----------
    prepaid_total = sum(o.total_paise for o in ds.order_views if o.payment_method == "prepaid")
    cod_delivered = [c for c in ds.cod_views if c.delivered_at is not None]
    cod_collected = sum(c.total_paise for c in cod_delivered)

    processed_refunds = sum(r.amount_paise for r in ds.refunds if r.status == "processed")

    # refunds that reversed a duplicate charge do not reduce legitimate revenue
    duplicate_reversals = 0
    for o in ds.order_views:
        if len(o.captures) > 1 and sum(a for _, a, _, _ in o.captures) > o.total_paise:
            duplicate_reversals += sum(a for _, _, a in o.refunds)

    # in-window dispute deductions (open/lost, opened on or before as-of)
    dispute_deductions = 0
    for d in ds.chargebacks_raw:
        if d["status"] in ("open", "lost") and d["opened_at"] <= as_of:
            dispute_deductions += d["amount_paise"]

    expected = (
        prepaid_total
        + cod_collected
        - processed_refunds
        + duplicate_reversals
        - dispute_deductions
    )

    # ---------------- received (actual bank money) --------------------------
    received_batches = sum(
        b.bank_credit_paise for b in ds.batches if b.bank_credit_paise is not None
    )
    cod_received = sum(ds.bank_credits_by_ref.values())
    received = received_batches + cod_received

    # ---------------- in transit --------------------------------------------
    # COD money still legitimately on its way: delivered, inside the 10-day
    # window, and not yet remitted (remitted cash is already 'received').
    not_yet_due = sum(
        c.total_paise for c in cod_delivered
        if not c.remittance_ref
        and (c.delivered_at + timedelta(days=10)).date() >= as_of
    )
    from .reconciliation import SETTLEMENT_OVERDUE_DAYS
    within_cycle = sum(
        u.amount_paise for u in ds.unsettled
        if (u.captured_at + timedelta(days=SETTLEMENT_OVERDUE_DAYS)).date() >= as_of
    )
    in_transit = not_yet_due + within_cycle

    # ---------------- gateway fees & taxes (all settlement batches) ---------
    fees = 0
    for r in ds.records["rsettlements"]:
        fees += r["fee_paise"] + r["tax_paise"]
    for r in ds.records["csettlements"]:
        fees += r["service_charge_paise"] + r["service_tax_paise"]

    # ---------------- explained (signed impact of identified exceptions) ----
    explained_by_type: dict[str, int] = {}

    def add(kind: str, paise: int) -> None:
        explained_by_type[kind] = explained_by_type.get(kind, 0) + paise

    rp_settled = {r["entity_id"] for r in ds.records["rsettlements"]}
    cf_settled = {r["reference_id"] for r in ds.records["csettlements"]}

    for e in run.exceptions:
        if e.issue_type in ("PAID_BUT_FAILED", "MISSING_PAYMENT", "COD_MISSING_REMITTANCE"):
            add(e.issue_type, e.amount_paise)
        elif e.issue_type == "PAYMENT_AMOUNT_MISMATCH":
            # short => positive gap; excess => negative gap
            sign = 1 if "leaving" in e.explanation or "unpaid" in e.explanation else -1
            add(e.issue_type, sign * e.amount_paise)
        elif e.issue_type == "DUPLICATE_PAYMENT":
            add(e.issue_type, -e.amount_paise)          # excess cash received
        elif e.issue_type == "ORPHAN_PAYMENT":
            if e.payment_id in rp_settled or e.payment_id in cf_settled:
                add(e.issue_type, -e.amount_paise)      # settled orphans: cash with no order
            else:
                add(e.issue_type, 0)                    # unsettled orphans: no bank effect
        elif e.issue_type == "SETTLEMENT_MISSING":
            add(e.issue_type, e.amount_paise)           # captured, never batched
        elif e.issue_type == "COD_SHORT_REMITTANCE":
            add(e.issue_type, e.amount_paise)
        elif e.issue_type == "BANK_CREDIT_MISSING":
            add(e.issue_type, e.amount_paise)           # batch net never credited
        elif e.issue_type == "BANK_CREDIT_SHORT":
            add(e.issue_type, e.amount_paise)
        elif e.issue_type == "BANK_CREDIT_EXCESS":
            add(e.issue_type, -e.amount_paise)
        elif e.issue_type == "REFUND_FAILED":
            add(e.issue_type, 0)                        # customer liability, no bank gap
        else:
            add(e.issue_type, 0)

    explained = sum(explained_by_type.values())

    unexplained = expected - received - in_transit - fees - explained

    return FinancialSummary(
        expected_paise=expected,
        received_paise=received,
        in_transit_paise=in_transit,
        fees_paise=fees,
        explained_paise=explained,
        unexplained_paise=unexplained,
        balanced=unexplained == 0,
        order_value_paise=prepaid_total,
        cod_collected_paise=cod_collected,
        processed_refunds_paise=processed_refunds,
        dispute_deductions_paise=dispute_deductions,
        duplicate_reversals_paise=duplicate_reversals,
        bank_credits_paise=received_batches,
        cod_received_paise=cod_received,
        exception_by_type=explained_by_type,
    )
