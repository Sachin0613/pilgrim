"""Dataset loading: challenge CSVs or the Postgres database -> canonical records.

Canonical records are typed (datetime, int paise, date). The reconciliation
engine only ever sees canonical records, so CSV import and DB queries behave
identically. All money conversions happen exactly once, at the CSV edge.
"""
from __future__ import annotations

import csv
from datetime import datetime, date, timezone, timedelta
from pathlib import Path

from .reconciliation import (
    BatchView,
    CodView,
    OrphanPaymentView,
    OrderView,
    RefundView,
    UnsettledPaymentView,
    rupees_to_paise,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _ist(v):
    """Normalise an aware datetime to IST (canonical display timezone)."""
    if isinstance(v, datetime) and v.tzinfo is not None:
        return v.astimezone(IST)
    return v


def _p(value) -> int:
    return rupees_to_paise(value)


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# --------------------------------------------------------------- CSV -> canonical


def canonical_from_csv(data_dir: str | Path) -> dict[str, list[dict]]:
    d = Path(data_dir)

    orders = []
    for r in _read_csv(d / "store_orders.csv"):
        orders.append({
            "order_id": r["order_id"],
            "placed_at": _ist(datetime.fromisoformat(r["created_at"])),
            "total_paise": _p(r["total"]),
            "payment_method": r["payment_method"],
            "gateway": r["gateway"] or "",
            "financial_status": r["financial_status"],
            "delivered_at": _ist(datetime.fromisoformat(r["delivered_at"])) if r["delivered_at"] else None,
        })

    rp = [{
        "id": r["id"],
        "order_receipt": r["order_receipt"],
        "amount_paise": int(r["amount"]),
        "status": r["status"],
        "fee_paise": int(r["fee"]),
        "tax_paise": int(r["tax"]),
        "created_at": _ist(datetime.fromtimestamp(int(r["created_at"]), tz=timezone.utc)),
    } for r in _read_csv(d / "razorpay_payments.csv")]

    cf = [{
        "cf_payment_id": r["cf_payment_id"],
        "order_id": r["order_id"],
        "amount_paise": _p(r["payment_amount"]),
        "status": r["payment_status"],
        "service_charge_paise": _p(r["service_charge"]),
        "service_tax_paise": _p(r["service_tax"]),
        "payment_time": datetime.strptime(r["payment_time"], "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST),
    } for r in _read_csv(d / "cashfree_payments.csv")]

    refunds = [{
        "refund_id": r["refund_id"],
        "gateway": r["gateway"],
        "order_id": r["order_id"],
        "payment_id": r["payment_id"],
        "amount_paise": _p(r["amount"]),
        "status": r["status"],
        "created_at": _ist(datetime.fromisoformat(r["created_at"])),
    } for r in _read_csv(d / "refunds.csv")]

    chargebacks = [{
        "dispute_id": r["dispute_id"],
        "gateway": r["gateway"],
        "payment_id": r["payment_id"],
        "amount_paise": _p(r["amount"]),
        "status": r["status"],
        "opened_at": date.fromisoformat(r["opened_at"]),
    } for r in _read_csv(d / "chargebacks.csv")]

    rset = [{
        "settlement_id": r["settlement_id"],
        "type": r["type"],
        "entity_id": r["entity_id"],
        "amount_paise": int(r["amount"]),
        "fee_paise": int(r["fee"]),
        "tax_paise": int(r["tax"]),
        "settled_on": date.fromisoformat(r["settled_on"]),
        "utr": r["utr"],
    } for r in _read_csv(d / "razorpay_settlements.csv")]

    cset = [{
        "settlement_id": r["settlement_id"],
        "transfer_type": r["transfer_type"],
        "reference_id": r["reference_id"],
        "amount_paise": _p(r["amount"]),
        "service_charge_paise": _p(r["service_charge"]),
        "service_tax_paise": _p(r["service_tax"]),
        "settlement_date": datetime.strptime(r["settlement_date"], "%d/%m/%Y").date(),
        "utr_no": r["utr_no"],
    } for r in _read_csv(d / "cashfree_settlements.csv")]

    cod = [{
        "courier": r["courier"],
        "awb": r["awb"],
        "order_id": r["order_id"],
        "collected_paise": _p(r["cod_collected"]),
        "remitted_paise": _p(r["remitted_amount"]),
        "remittance_ref": r["remittance_ref"],
        "remittance_date": date.fromisoformat(r["remittance_date"]),
    } for r in _read_csv(d / "cod_remittances.csv")]

    bank = []
    for r in _read_csv(d / "bank_statement.csv"):
        narration = r["narration"]
        utr = None
        rem_ref = None
        if narration.startswith("NEFT/"):
            utr = narration.split("/")[1]
        elif narration.startswith("IMPS/"):
            rem_ref = narration.split("/")[1]
        bank.append({
            "txn_date": datetime.strptime(r["date"], "%d-%b-%Y").date(),
            "narration": narration,
            "credit_paise": _p(r["credit"]) if r["credit"].strip() else None,
            "debit_paise": _p(r["debit"]) if r["debit"].strip() else None,
            "utr": utr,
            "remittance_ref": rem_ref,
        })

    return {
        "orders": orders,
        "rp_payments": rp,
        "cf_payments": cf,
        "refunds": refunds,
        "chargebacks": chargebacks,
        "rsettlements": rset,
        "csettlements": cset,
        "cod": cod,
        "bank": bank,
    }


# --------------------------------------------------------------- Dataset build


class Dataset:
    """Canonical records -> normalised views for the reconciliation engine."""

    def __init__(self, records: dict[str, list[dict]]):
        self.records = records
        self.order_ids = {r["order_id"] for r in records["orders"]}
        self._rp_by_id = {r["id"]: r for r in records["rp_payments"]}
        self._cf_by_id = {r["cf_payment_id"]: r for r in records["cf_payments"]}
        self._build()

    @classmethod
    def from_csv(cls, data_dir: str | Path) -> "Dataset":
        return cls(canonical_from_csv(data_dir))

    def _build(self) -> None:
        records = self.records

        # --- captures & failed attempts per order
        captures: dict[str, list] = {}
        failed: dict[str, list] = {}
        for r in records["rp_payments"]:
            oid = r["order_receipt"]
            if r["status"] == "captured":
                captures.setdefault(oid, []).append(
                    (r["id"], r["amount_paise"], "razorpay", r["created_at"])
                )
            else:
                failed.setdefault(oid, []).append((r["id"], r["amount_paise"], "razorpay"))
        for r in records["cf_payments"]:
            oid = r["order_id"]
            if r["status"] == "SUCCESS":
                captures.setdefault(oid, []).append(
                    (r["cf_payment_id"], r["amount_paise"], "cashfree", r["payment_time"])
                )
            else:
                failed.setdefault(oid, []).append((r["cf_payment_id"], r["amount_paise"], "cashfree"))

        # --- refunds
        refunds_by_order: dict[str, list] = {}
        self.refunds: list[RefundView] = []
        for r in records["refunds"]:
            rv = RefundView(
                refund_id=r["refund_id"],
                order_id=r["order_id"],
                payment_id=r["payment_id"],
                gateway=r["gateway"],
                amount_paise=r["amount_paise"],
                status=r["status"],
                created_at=r["created_at"],
            )
            self.refunds.append(rv)
            refunds_by_order.setdefault(rv.order_id, []).append(
                (rv.refund_id, rv.payment_id, rv.amount_paise)
            )

        # --- settlement batches + settlement-only payment evidence
        self.batches: list[BatchView] = []
        settled_entity_ids: set[str] = set()
        settlement_only_entities: list[tuple[str, int, str]] = []

        known_rp = set(self._rp_by_id)
        known_cf = set(self._cf_by_id)

        rp_groups: dict[str, list[dict]] = {}
        for r in records["rsettlements"]:
            rp_groups.setdefault(r["settlement_id"], []).append(r)
            if r["type"] == "payment":
                settled_entity_ids.add(r["entity_id"])
                if r["entity_id"] not in known_rp:
                    settlement_only_entities.append((r["entity_id"], r["amount_paise"], "razorpay"))
        for sid, rows in rp_groups.items():
            net = sum(r["amount_paise"] - r["fee_paise"] - r["tax_paise"] for r in rows)
            self.batches.append(BatchView(
                settlement_id=sid, gateway="razorpay", utr=rows[0]["utr"],
                net_paise=net, settled_on=rows[0]["settled_on"],
            ))

        cf_groups: dict[str, list[dict]] = {}
        for r in records["csettlements"]:
            cf_groups.setdefault(r["settlement_id"], []).append(r)
            if r["transfer_type"] == "PAYMENT":
                settled_entity_ids.add(r["reference_id"])
                if r["reference_id"] not in known_cf:
                    settlement_only_entities.append(
                        (r["reference_id"], r["amount_paise"], "cashfree")
                    )
        for sid, rows in cf_groups.items():
            net = sum(
                r["amount_paise"] - r["service_charge_paise"] - r["service_tax_paise"]
                for r in rows
            )
            self.batches.append(BatchView(
                settlement_id=sid, gateway="cashfree", utr=rows[0]["utr_no"],
                net_paise=net, settled_on=rows[0]["settlement_date"],
            ))

        # --- bank credits keyed by UTR / remittance reference
        self.bank_credits_by_utr: dict[str, int] = {}
        self.bank_credits_by_ref: dict[str, int] = {}
        self.bank_total_credit_paise = 0
        for r in records["bank"]:
            if r["credit_paise"]:
                self.bank_total_credit_paise += r["credit_paise"]
                if r["utr"]:
                    self.bank_credits_by_utr[r["utr"]] = r["credit_paise"]
                if r["remittance_ref"]:
                    self.bank_credits_by_ref[r["remittance_ref"]] = r["credit_paise"]

        for b in self.batches:
            b.bank_credit_paise = self.bank_credits_by_utr.get(b.utr)

        # --- month-boundary: settlement-only payments -> prepaid orders with
        # zero payment records (amount + gateway keyed; COD can never consume)
        pool: dict[tuple[int, str], list[str]] = {}
        for eid, amt, gw in settlement_only_entities:
            pool.setdefault((amt, gw), []).append(eid)

        self.order_views: list[OrderView] = []
        for r in records["orders"]:
            oid = r["order_id"]
            settled_only: list[tuple[str, int]] = []
            has_any_record = oid in captures or oid in failed
            key = (r["total_paise"], r["gateway"])
            if r["payment_method"] == "prepaid" and not has_any_record and pool.get(key):
                settled_only.append((pool[key].pop(), r["total_paise"]))
            self.order_views.append(OrderView(
                order_id=oid,
                total_paise=r["total_paise"],
                payment_method=r["payment_method"],
                gateway=r["gateway"],
                financial_status=r["financial_status"],
                created_at=r["placed_at"],
                delivered_at=r["delivered_at"],
                captures=captures.get(oid, []),
                failed=failed.get(oid, []),
                settled_only=settled_only,
                refunds=refunds_by_order.get(oid, []),
            ))

        # --- orphan captures (order does not exist in store export)
        self.orphans: list[OrphanPaymentView] = []
        for r in records["rp_payments"]:
            if r["status"] == "captured" and r["order_receipt"] not in self.order_ids:
                self.orphans.append(OrphanPaymentView(
                    payment_id=r["id"], reference=r["order_receipt"],
                    amount_paise=r["amount_paise"],
                ))
        for r in records["cf_payments"]:
            if r["status"] == "SUCCESS" and r["order_id"] not in self.order_ids:
                self.orphans.append(OrphanPaymentView(
                    payment_id=r["cf_payment_id"], reference=r["order_id"],
                    amount_paise=r["amount_paise"],
                ))

        # --- captured payments never settled (excluding orphans)
        self.unsettled: list[UnsettledPaymentView] = []
        for r in records["rp_payments"]:
            if (r["status"] == "captured" and r["id"] not in settled_entity_ids
                    and r["order_receipt"] in self.order_ids):
                self.unsettled.append(UnsettledPaymentView(
                    payment_id=r["id"], order_id=r["order_receipt"],
                    amount_paise=r["amount_paise"], captured_at=r["created_at"],
                ))
        for r in records["cf_payments"]:
            if (r["status"] == "SUCCESS" and r["cf_payment_id"] not in settled_entity_ids
                    and r["order_id"] in self.order_ids):
                self.unsettled.append(UnsettledPaymentView(
                    payment_id=r["cf_payment_id"], order_id=r["order_id"],
                    amount_paise=r["amount_paise"], captured_at=r["payment_time"],
                ))

        # --- COD views
        cod_by_order = {r["order_id"]: r for r in records["cod"]}
        self.cod_views: list[CodView] = []
        for r in records["orders"]:
            if r["payment_method"] != "cod":
                continue
            row = cod_by_order.get(r["order_id"])
            if row:
                self.cod_views.append(CodView(
                    order_id=r["order_id"], awb=row["awb"],
                    total_paise=r["total_paise"], delivered_at=r["delivered_at"],
                    collected_paise=row["collected_paise"],
                    remitted_paise=row["remitted_paise"],
                    remittance_ref=row["remittance_ref"],
                    remittance_date=row["remittance_date"],
                ))
            else:
                self.cod_views.append(CodView(
                    order_id=r["order_id"], awb="",
                    total_paise=r["total_paise"], delivered_at=r["delivered_at"],
                    collected_paise=None,
                ))

        # --- chargebacks raw (summary reads them)
        self.chargebacks_raw = records["chargebacks"]
