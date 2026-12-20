"""SQLAlchemy ORM models — mirror of the Supabase schema."""
from __future__ import annotations

import uuid
from datetime import datetime, date

from sqlalchemy import (
    String, BigInteger, Integer, Boolean, Text, Date, DateTime, JSON, Uuid,
    ForeignKey, CheckConstraint, UniqueConstraint, Index, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    file_name: Mapped[str] = mapped_column(Text)
    file_type: Mapped[str] = mapped_column(Text)
    file_hash: Mapped[str] = mapped_column(Text)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(Text, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (UniqueConstraint("file_type", "file_hash"),)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    order_id: Mapped[str] = mapped_column(Text, unique=True)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    customer_email: Mapped[str | None] = mapped_column(Text)
    subtotal_paise: Mapped[int] = mapped_column(BigInteger)
    discount_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    shipping_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    total_paise: Mapped[int] = mapped_column(BigInteger)
    payment_method: Mapped[str] = mapped_column(Text)
    gateway: Mapped[str | None] = mapped_column(Text)
    financial_status: Mapped[str] = mapped_column(Text)
    fulfillment_status: Mapped[str | None] = mapped_column(Text)
    delivery_status: Mapped[str | None] = mapped_column(Text)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tags: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    gateway: Mapped[str] = mapped_column(Text)
    payment_id: Mapped[str] = mapped_column(Text)
    order_ref: Mapped[str] = mapped_column(Text)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text)
    method: Mapped[str | None] = mapped_column(Text)
    fee_paise: Mapped[int] = mapped_column(Integer, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, default=0)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (UniqueConstraint("gateway", "payment_id"),)


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    refund_id: Mapped[str] = mapped_column(Text, unique=True)
    gateway: Mapped[str] = mapped_column(Text)
    order_ref: Mapped[str] = mapped_column(Text)
    payment_ref: Mapped[str] = mapped_column(Text)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class Chargeback(Base):
    __tablename__ = "chargebacks"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    dispute_id: Mapped[str] = mapped_column(Text, unique=True)
    gateway: Mapped[str] = mapped_column(Text)
    payment_ref: Mapped[str] = mapped_column(Text)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    opened_at: Mapped[date] = mapped_column(Date)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class Settlement(Base):
    __tablename__ = "settlements"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    gateway: Mapped[str] = mapped_column(Text)
    settlement_id: Mapped[str] = mapped_column(Text)
    transfer_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[str] = mapped_column(Text)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    fee_paise: Mapped[int] = mapped_column(Integer, default=0)
    tax_paise: Mapped[int] = mapped_column(Integer, default=0)
    settled_on: Mapped[date] = mapped_column(Date)
    utr: Mapped[str] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (UniqueConstraint("gateway", "settlement_id", "transfer_type", "entity_id"),)


class CodRemittance(Base):
    __tablename__ = "cod_remittances"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    courier: Mapped[str] = mapped_column(Text)
    awb: Mapped[str] = mapped_column(Text, unique=True)
    order_ref: Mapped[str] = mapped_column(Text)
    collected_paise: Mapped[int] = mapped_column(BigInteger)
    remitted_paise: Mapped[int] = mapped_column(BigInteger)
    remittance_ref: Mapped[str] = mapped_column(Text)
    remittance_date: Mapped[date] = mapped_column(Date)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class BankTransaction(Base):
    __tablename__ = "bank_transactions"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    import_batch_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("import_batches.id"))
    txn_date: Mapped[date] = mapped_column(Date)
    narration: Mapped[str] = mapped_column(Text)
    credit_paise: Mapped[int | None] = mapped_column(BigInteger)
    debit_paise: Mapped[int | None] = mapped_column(BigInteger)
    balance_paise: Mapped[int | None] = mapped_column(BigInteger)
    utr: Mapped[str | None] = mapped_column(Text)
    remittance_ref: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(Text, unique=True)
    event_type: Mapped[str] = mapped_column(Text)
    gateway: Mapped[str | None] = mapped_column(Text)
    payment_ref: Mapped[str | None] = mapped_column(Text)
    order_ref: Mapped[str | None] = mapped_column(Text)
    refund_ref: Mapped[str | None] = mapped_column(Text)
    amount_paise: Mapped[int | None] = mapped_column(BigInteger)
    payload: Mapped[dict] = mapped_column(JSON)
    signature_valid: Mapped[bool] = mapped_column(Boolean, default=False)
    processing_status: Mapped[str] = mapped_column(Text, default="received")
    error_message: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, default="running")
    as_of: Mapped[date] = mapped_column(Date)
    total_exceptions: Mapped[int] = mapped_column(Integer, default=0)
    rules_version: Mapped[str] = mapped_column(Text, default="1.0")
    summary: Mapped[dict | None] = mapped_column(JSON)


class ExceptionRow(Base):
    __tablename__ = "exceptions"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    run_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("reconciliation_runs.id"))
    issue_type: Mapped[str] = mapped_column(Text)
    order_ref: Mapped[str] = mapped_column(Text, default="")
    payment_ref: Mapped[str] = mapped_column(Text, default="")
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    explanation: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExceptionNote(Base):
    __tablename__ = "exception_notes"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    exception_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("exceptions.id", ondelete="CASCADE"))
    author: Mapped[str] = mapped_column(Text, default="finance")
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(Text, default="system")
    action: Mapped[str] = mapped_column(Text)
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[str | None] = mapped_column(Text)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
