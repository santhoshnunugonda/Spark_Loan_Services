from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.db.models import Customer, EMISchedule, Loan, Payment
from app.schemas.agent_contracts import (
    CustomerRecord,
    LoanRecord,
    PaymentRecord,
    ScheduleRecord,
)


def _to_customer_record(c: Customer) -> CustomerRecord:
    return CustomerRecord(
        customer_id=c.customer_id,
        full_name=c.full_name,
        email=c.email,
        phone=c.phone,
        role=c.role,
        kyc_status=c.kyc_status,
        credit_score=c.credit_score,
        monthly_income=float(c.monthly_income),
    )


def _to_loan_record(loan: Loan) -> LoanRecord:
    return LoanRecord(
        loan_id=loan.loan_id,
        customer_id=loan.customer_id,
        loan_type=loan.loan_type,
        principal_amount=float(loan.principal_amount),
        interest_rate=float(loan.interest_rate),
        previous_interest_rate=float(loan.previous_interest_rate) if loan.previous_interest_rate is not None else None,
        rate_type=loan.rate_type,
        tenure_months=loan.tenure_months,
        remaining_tenure_months=loan.remaining_tenure_months,
        current_emi=float(loan.current_emi),
        previous_emi=float(loan.previous_emi) if loan.previous_emi is not None else None,
        emi_change_reason=loan.emi_change_reason,
        outstanding_balance=float(loan.outstanding_balance),
        next_due_date=loan.next_due_date,
        deferments_used=loan.deferments_used,
        missed_payments_count=loan.missed_payments_count,
        status=loan.status,
        disbursement_date=loan.disbursement_date,
        maturity_date=loan.maturity_date,
    )


def get_customer_details(db: Session, customer_id: str) -> Optional[CustomerRecord]:
    """Controlled SQL function 1: Fetch authenticated customer profile."""
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    return _to_customer_record(customer) if customer else None


def get_customer_loans(db: Session, customer_id: str) -> list[LoanRecord]:
    """Controlled SQL function 2: Fetch all loan accounts linked to customer_id."""
    loans = (
        db.query(Loan)
        .filter(Loan.customer_id == customer_id)
        .order_by(Loan.loan_id.asc())
        .all()
    )
    return [_to_loan_record(l) for l in loans]


def get_loan_details(
    db: Session, loan_id: str, customer_id: Optional[str] = None
) -> Optional[LoanRecord]:
    """Controlled SQL function 3: Fetch specific loan details enforcing optional customer ownership."""
    query = db.query(Loan).filter(Loan.loan_id == loan_id)
    if customer_id:
        query = query.filter(Loan.customer_id == customer_id)
    loan = query.first()
    return _to_loan_record(loan) if loan else None


def get_outstanding_balance(
    db: Session, loan_id: str, customer_id: Optional[str] = None
) -> Optional[dict]:
    """Controlled SQL function 4: Fetch exact outstanding balance & EMI summary."""
    loan = get_loan_details(db, loan_id=loan_id, customer_id=customer_id)
    if not loan:
        return None
    return {
        "loan_id": loan.loan_id,
        "loan_type": loan.loan_type,
        "outstanding_balance": loan.outstanding_balance,
        "principal_amount": loan.principal_amount,
        "current_emi": loan.current_emi,
        "interest_rate": loan.interest_rate,
        "remaining_tenure_months": loan.remaining_tenure_months,
        "next_due_date": loan.next_due_date.isoformat(),
    }


def get_payment_history(
    db: Session, customer_id: str, loan_id: Optional[str] = None, limit: int = 20
) -> list[PaymentRecord]:
    """Controlled SQL payment retrieval for Payment & Policy Agent."""
    query = db.query(Payment).filter(Payment.customer_id == customer_id)
    if loan_id:
        query = query.filter(Payment.loan_id == loan_id)
    rows = query.order_by(Payment.payment_date.desc()).limit(limit).all()
    return [
        PaymentRecord(
            payment_id=p.payment_id,
            loan_id=p.loan_id,
            customer_id=p.customer_id,
            transaction_ref=p.transaction_ref,
            amount=float(p.amount),
            payment_date=p.payment_date,
            payment_mode=p.payment_mode,
            status=p.status,
            remarks=p.remarks,
        )
        for p in rows
    ]


def get_payment_schedule(db: Session, loan_id: str) -> list[ScheduleRecord]:
    """Controlled SQL EMI schedule retrieval."""
    rows = (
        db.query(EMISchedule)
        .filter(EMISchedule.loan_id == loan_id)
        .order_by(EMISchedule.installment_number.asc())
        .all()
    )
    return [
        ScheduleRecord(
            schedule_id=s.schedule_id,
            loan_id=s.loan_id,
            installment_number=s.installment_number,
            due_date=s.due_date,
            scheduled_emi=float(s.scheduled_emi),
            principal_component=float(s.principal_component),
            interest_component=float(s.interest_component),
            status=s.status,
        )
        for s in rows
    ]


def get_unconfirmed_payments(
    db: Session, customer_id: str, loan_id: Optional[str] = None
) -> list[PaymentRecord]:
    """Controlled SQL check for pending, failed, or reversed payments."""
    query = db.query(Payment).filter(
        Payment.customer_id == customer_id,
        Payment.status.in_(["pending", "failed", "reversed"]),
    )
    if loan_id:
        query = query.filter(Payment.loan_id == loan_id)
    rows = query.order_by(Payment.payment_date.desc()).all()
    return [
        PaymentRecord(
            payment_id=p.payment_id,
            loan_id=p.loan_id,
            customer_id=p.customer_id,
            transaction_ref=p.transaction_ref,
            amount=float(p.amount),
            payment_date=p.payment_date,
            payment_mode=p.payment_mode,
            status=p.status,
            remarks=p.remarks,
        )
        for p in rows
    ]


CONTROLLED_SQL_FUNCTIONS = {
    "get_customer_details": get_customer_details,
    "get_customer_loans": get_customer_loans,
    "get_loan_details": get_loan_details,
    "get_outstanding_balance": get_outstanding_balance,
}

