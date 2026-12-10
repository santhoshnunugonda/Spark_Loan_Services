from __future__ import annotations

from datetime import date, datetime, timezone
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    customer_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="customer", nullable=False)
    kyc_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    credit_score: Mapped[int] = mapped_column(Integer, default=720, nullable=False)
    monthly_income: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    loans: Mapped[list["Loan"]] = relationship(back_populates="customer", cascade="all, delete-orphan")


class Loan(Base):
    __tablename__ = "loans"

    loan_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    loan_type: Mapped[str] = mapped_column(String(64), nullable=False)
    principal_amount: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=False)
    interest_rate: Mapped[float] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=False)
    previous_interest_rate: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False), nullable=True)
    rate_type: Mapped[str] = mapped_column(String(24), default="floating", nullable=False)
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    current_emi: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    previous_emi: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=True)
    emi_change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    outstanding_balance: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=False)
    next_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    deferments_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missed_payments_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    disbursement_date: Mapped[date] = mapped_column(Date, nullable=False)
    maturity_date: Mapped[date] = mapped_column(Date, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer: Mapped["Customer"] = relationship(back_populates="loans")


class EMISchedule(Base):
    __tablename__ = "emi_schedule"
    __table_args__ = (UniqueConstraint("loan_id", "installment_number", name="uq_loan_installment"),)

    schedule_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loan_id: Mapped[str] = mapped_column(ForeignKey("loans.loan_id", ondelete="CASCADE"), index=True)
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_emi: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    principal_component: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    interest_component: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="upcoming", nullable=False)


class Payment(Base):
    __tablename__ = "payments"

    payment_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    loan_id: Mapped[str] = mapped_column(ForeignKey("loans.loan_id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    transaction_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    payment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    entry_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    loan_id: Mapped[str] = mapped_column(ForeignKey("loans.loan_id", ondelete="CASCADE"), index=True)
    payment_id: Mapped[str | None] = mapped_column(ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), nullable=False)
    interest_applied: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), default=0.0, nullable=False)
    principal_applied: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), default=0.0, nullable=False)
    fee_applied: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False), default=0.0, nullable=False)
    balance_before: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=False)
    balance_after: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_keys"

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(32), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SchemaMigration(Base):
    __tablename__ = "schema_migrations"

    version: Mapped[str] = mapped_column(String(64), primary_key=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SchedulerLock(Base):
    __tablename__ = "scheduler_locks"

    lock_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    locked_by: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LoanDocument(Base):
    __tablename__ = "loan_documents"

    doc_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    loan_id: Mapped[str | None] = mapped_column(ForeignKey("loans.loan_id", ondelete="SET NULL"), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.customer_id", ondelete="SET NULL"), nullable=True)
    doc_name: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(48), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PolicyDocument(Base):
    """Database-backed uploaded policy documents so RAG persists across serverless cold starts."""

    __tablename__ = "policy_documents"

    doc_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    doc_name: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pages_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ServicingRequest(Base):
    __tablename__ = "servicing_requests"

    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    loan_id: Mapped[str | None] = mapped_column(ForeignKey("loans.loan_id", ondelete="SET NULL"), nullable=True)
    intent: Mapped[str] = mapped_column(String(64), nullable=False)
    user_query: Mapped[str] = mapped_column(Text, nullable=False)
    customer_response: Mapped[str] = mapped_column(Text, nullable=False)
    bank_summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requires_customer_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_consented: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_bank_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bank_approval_status: Mapped[str] = mapped_column(String(32), default="not_required", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    loan_id: Mapped[str | None] = mapped_column(ForeignKey("loans.loan_id", ondelete="SET NULL"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    action_required: Mapped[str] = mapped_column(String(128), nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    loan_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

