from __future__ import annotations

import os
import socket
import uuid
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.agents.calculators import compute_loan_health
from app.db.models import Alert, AuditLog, Loan, SchedulerLock
from app.db.session import session_scope
from app.db.sql_tools import get_customer_details, get_loan_details, get_payment_history, get_payment_schedule
from app.services.pdf_report import generate_loan_health_pdf

_WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"


def _acquire_scheduler_lock(db: Session, lock_name: str = "periodic_loan_monitoring", ttl_seconds: int = 300) -> bool:
    """Prevent duplicate periodic scans across concurrent workers or cron invocations."""
    now = datetime.now(timezone.utc)
    lock = db.query(SchedulerLock).filter(SchedulerLock.lock_name == lock_name).first()
    if lock:
        exp = lock.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > now and lock.locked_by != _WORKER_ID:
            return False
        lock.locked_by = _WORKER_ID
        lock.expires_at = now + timedelta(seconds=ttl_seconds)
    else:
        db.add(SchedulerLock(lock_name=lock_name, locked_by=_WORKER_ID, expires_at=now + timedelta(seconds=ttl_seconds)))
    db.commit()
    return True


def _release_scheduler_lock(db: Session, lock_name: str = "periodic_loan_monitoring") -> None:
    lock = db.query(SchedulerLock).filter(SchedulerLock.lock_name == lock_name, SchedulerLock.locked_by == _WORKER_ID).first()
    if lock:
        lock.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()


def _create_alert_if_missing(
    db: Session,
    customer_id: str,
    loan_id: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    action_required: str,
) -> bool:
    existing = (
        db.query(Alert)
        .filter(
            Alert.customer_id == customer_id,
            Alert.loan_id == loan_id,
            Alert.alert_type == alert_type,
            Alert.is_resolved == False,  # noqa: E712
        )
        .first()
    )
    if existing:
        return False

    db.add(
        Alert(
            alert_id=str(uuid.uuid4()),
            customer_id=customer_id,
            loan_id=loan_id,
            alert_type=alert_type,
            severity=severity,
            title=title,
            message=message,
            action_required=action_required,
            is_resolved=False,
        )
    )
    return True


def run_periodic_loan_monitoring(generate_pdfs: bool = False) -> dict:
    """Scheduled 4-agent-aligned monitoring pass protected by distributed DB lock."""
    today = date.today()
    alerts_created = 0
    reports_generated = 0
    loans_scanned = 0

    with session_scope() as db:
        if not _acquire_scheduler_lock(db):
            return {
                "loans_scanned": 0,
                "alerts_created": 0,
                "reports_generated": 0,
                "timestamp": datetime.now(timezone.utc),
            }
        try:
            loans = db.query(Loan).filter(Loan.status.in_(["active", "deferred", "delinquent"])).all()
            for loan_orm in loans:
                loans_scanned += 1
                customer = get_customer_details(db, loan_orm.customer_id)
                loan = get_loan_details(db, loan_orm.loan_id)
                if not customer or not loan:
                    continue

                payments = get_payment_history(db, customer.customer_id, loan.loan_id)
                schedule = get_payment_schedule(db, loan.loan_id)

                # 1. Upcoming EMI due within 5 days
                if today <= loan.next_due_date <= today + timedelta(days=5):
                    if _create_alert_if_missing(
                        db,
                        customer.customer_id,
                        loan.loan_id,
                        "upcoming_emi",
                        "info",
                        f"Upcoming EMI on {loan.loan_id}",
                        f"Installment of ₹{loan.current_emi:,.2f} is due on {loan.next_due_date.isoformat()}.",
                        "Payment reminder",
                    ):
                        alerts_created += 1

                # 2. Unconfirmed / failed payments
                unconfirmed = [p for p in payments if p.status in {"pending", "pending_settlement", "failed", "reversed"}]
                if unconfirmed:
                    p0 = unconfirmed[0]
                    if _create_alert_if_missing(
                        db,
                        customer.customer_id,
                        loan.loan_id,
                        "payment_unconfirmed",
                        "warning",
                        f"Payment {p0.status.title()} ({p0.transaction_ref})",
                        f"Transaction {p0.transaction_ref} (₹{p0.amount:,.2f}) requires reconciliation.",
                        "Payment-status alert",
                    ):
                        alerts_created += 1

                # 3. Missing / pending KYC documents
                if customer.kyc_status != "verified":
                    if _create_alert_if_missing(
                        db,
                        customer.customer_id,
                        loan.loan_id,
                        "missing_document",
                        "warning",
                        "Missing / Renewal KYC Document",
                        f"Customer KYC status is '{customer.kyc_status}'. Updated verification required.",
                        "Document reminder",
                    ):
                        alerts_created += 1

                # 4. Health & optional PDF summary
                if generate_pdfs:
                    health = compute_loan_health(customer, loan, payments, schedule)
                    generate_loan_health_pdf(customer, loan, payments, health)
                    reports_generated += 1

            db.add(
                AuditLog(
                    audit_id=str(uuid.uuid4()),
                    request_id=None,
                    customer_id=None,
                    loan_id=None,
                    agent_name="scheduler_monitor",
                    action="periodic_loan_scan",
                    details_json={
                        "loans_scanned": loans_scanned,
                        "alerts_created": alerts_created,
                        "reports_generated": reports_generated,
                    },
                )
            )
        finally:
            _release_scheduler_lock(db)

    return {
        "loans_scanned": loans_scanned,
        "alerts_created": alerts_created,
        "reports_generated": reports_generated,
        "timestamp": datetime.now(timezone.utc),
    }
