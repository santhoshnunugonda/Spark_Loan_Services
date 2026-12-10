from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Alert, Customer, EMISchedule, LedgerEntry, Loan, Payment

PBKDF2_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Hash password with salted PBKDF2-HMAC-SHA256 (310,000 iterations)."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"{PBKDF2_ALGORITHM}${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def is_legacy_hash(password_hash: str) -> bool:
    return not password_hash.startswith(f"{PBKDF2_ALGORITHM}$")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify PBKDF2-HMAC-SHA256 hashes and support legacy SHA-256 hashes for login migration."""
    if not is_legacy_hash(password_hash):
        try:
            _alg, iter_str, salt, expected_hex = password_hash.split("$", 3)
            iterations = int(iter_str)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
            return hmac.compare_digest(dk.hex(), expected_hex)
        except Exception:
            return False

    legacy = hashlib.sha256(f"sparx-salt:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, password_hash)


def seed_demo_data(db: Session) -> None:
    """Idempotently populate realistic customers, loans, schedules, payments, and alerts."""
    if db.query(Customer).first() is not None:
        return

    today = date.today()
    now = datetime.now(timezone.utc)

    customers = [
        Customer(
            customer_id="CUST-101",
            full_name="Aarav Mehta",
            email="aarav.mehta@example.com",
            phone="+1-555-0141",
            password_hash=hash_password("demo123"),
            role="customer",
            kyc_status="verified",
            credit_score=765,
            monthly_income=8500.00,
        ),
        Customer(
            customer_id="CUST-102",
            full_name="Priya Nair",
            email="priya.nair@example.com",
            phone="+1-555-0188",
            password_hash=hash_password("demo123"),
            role="customer",
            kyc_status="pending_renewal",
            credit_score=695,
            monthly_income=5200.00,
        ),
        Customer(
            customer_id="OFFICER-01",
            full_name="Vikram Rao (Bank Officer)",
            email="officer@sparxbank.com",
            phone="+1-555-0100",
            password_hash=hash_password("officer123"),
            role="bank_officer",
            kyc_status="verified",
            credit_score=800,
            monthly_income=12000.00,
        ),
    ]
    db.add_all(customers)
    db.flush()

    loans = [
        Loan(
            loan_id="LN-1001",
            customer_id="CUST-101",
            loan_type="Home Loan",
            principal_amount=250000.00,
            interest_rate=8.75,
            previous_interest_rate=8.25,
            rate_type="floating",
            tenure_months=240,
            remaining_tenure_months=198,
            current_emi=2248.50,
            previous_emi=2169.10,
            emi_change_reason="Quarterly EBLR benchmark reset (+0.50% p.a. from 8.25% to 8.75% effective Oct 2026 under Clause 4.2).",
            outstanding_balance=218450.00,
            next_due_date=today + timedelta(days=4),
            deferments_used=0,
            missed_payments_count=0,
            status="active",
            disbursement_date=today - timedelta(days=1275),
            maturity_date=today + timedelta(days=198 * 30),
        ),
        Loan(
            loan_id="LN-1002",
            customer_id="CUST-101",
            loan_type="Auto Loan",
            principal_amount=32000.00,
            interest_rate=9.50,
            previous_interest_rate=9.50,
            rate_type="fixed",
            tenure_months=60,
            remaining_tenure_months=34,
            current_emi=672.06,
            previous_emi=672.06,
            emi_change_reason=None,
            outstanding_balance=19840.00,
            next_due_date=today + timedelta(days=12),
            deferments_used=0,
            missed_payments_count=0,
            status="active",
            disbursement_date=today - timedelta(days=790),
            maturity_date=today + timedelta(days=34 * 30),
        ),
        Loan(
            loan_id="LN-2001",
            customer_id="CUST-102",
            loan_type="Personal Loan",
            principal_amount=24000.00,
            interest_rate=11.75,
            previous_interest_rate=11.75,
            rate_type="floating",
            tenure_months=48,
            remaining_tenure_months=30,
            current_emi=629.30,
            previous_emi=629.30,
            emi_change_reason=None,
            outstanding_balance=16420.00,
            next_due_date=today + timedelta(days=3),
            deferments_used=0,
            missed_payments_count=1,
            status="active",
            disbursement_date=today - timedelta(days=545),
            maturity_date=today + timedelta(days=30 * 30),
        ),
    ]
    db.add_all(loans)
    db.flush()

    schedules = [
        EMISchedule(
            loan_id="LN-1001",
            installment_number=41,
            due_date=today - timedelta(days=56),
            scheduled_emi=2169.10,
            principal_component=660.10,
            interest_component=1509.00,
            status="paid",
        ),
        EMISchedule(
            loan_id="LN-1001",
            installment_number=42,
            due_date=today - timedelta(days=26),
            scheduled_emi=2248.50,
            principal_component=655.63,
            interest_component=1592.87,
            status="paid",
        ),
        EMISchedule(
            loan_id="LN-1001",
            installment_number=43,
            due_date=today + timedelta(days=4),
            scheduled_emi=2248.50,
            principal_component=660.41,
            interest_component=1588.09,
            status="upcoming",
        ),
        EMISchedule(
            loan_id="LN-1002",
            installment_number=27,
            due_date=today + timedelta(days=12),
            scheduled_emi=672.06,
            principal_component=515.00,
            interest_component=157.06,
            status="upcoming",
        ),
        EMISchedule(
            loan_id="LN-2001",
            installment_number=19,
            due_date=today + timedelta(days=3),
            scheduled_emi=629.30,
            principal_component=468.52,
            interest_component=160.78,
            status="upcoming",
        ),
    ]
    db.add_all(schedules)
    db.flush()

    payments = [
        Payment(
            payment_id="PAY-9001",
            loan_id="LN-1001",
            customer_id="CUST-101",
            transaction_ref="UTR-20261005-8841",
            amount=2169.10,
            payment_date=now - timedelta(days=56),
            payment_mode="AutoDebit",
            status="confirmed",
            remarks="Installment #41 settled prior to EBLR rate reset",
        ),
        Payment(
            payment_id="PAY-9002",
            loan_id="LN-1001",
            customer_id="CUST-101",
            transaction_ref="UTR-20261105-9120",
            amount=2248.50,
            payment_date=now - timedelta(days=26),
            payment_mode="AutoDebit",
            status="confirmed",
            remarks="Installment #42 settled at revised EMI after +0.50% EBLR reset",
        ),
        Payment(
            payment_id="PAY-9003",
            loan_id="LN-1001",
            customer_id="CUST-101",
            transaction_ref="ACH-20261204-5521",
            amount=2248.50,
            payment_date=now - timedelta(days=3),
            payment_mode="ACH",
            status="pending",
            remarks="Clearing pending > 48 hours at partner ACH gateway",
        ),
        Payment(
            payment_id="PAY-9004",
            loan_id="LN-1002",
            customer_id="CUST-101",
            transaction_ref="UPI-20261118-3302",
            amount=672.06,
            payment_date=now - timedelta(days=19),
            payment_mode="UPI",
            status="confirmed",
            remarks="Installment #26 cleared",
        ),
        Payment(
            payment_id="PAY-9005",
            loan_id="LN-2001",
            customer_id="CUST-102",
            transaction_ref="ACH-20261101-7719",
            amount=629.30,
            payment_date=now - timedelta(days=36),
            payment_mode="ACH",
            status="failed",
            remarks="Insufficient funds on initial debit attempt",
        ),
    ]
    db.add_all(payments)
    db.flush()

    alerts = [
        Alert(
            alert_id="ALT-INIT-01",
            customer_id="CUST-101",
            loan_id="LN-1001",
            alert_type="payment_unconfirmed",
            severity="warning",
            title="Pending ACH Payment Reconciliation",
            message="Transaction ACH-20261204-5521 for ₹2,248.50 has remained pending beyond 48 hours.",
            action_required="Payment-status alert",
            is_resolved=False,
        ),
        Alert(
            alert_id="ALT-INIT-02",
            customer_id="CUST-102",
            loan_id="LN-2001",
            alert_type="missing_document",
            severity="warning",
            title="KYC Renewal Document Required",
            message="Customer KYC status is pending_renewal. Please upload updated identity verification.",
            action_required="Document reminder",
            is_resolved=False,
        ),
    ]
    db.add_all(alerts)
    db.flush()

    ledger_entries = [
        LedgerEntry(
            entry_id="LED-INIT-01",
            loan_id="LN-1001",
            payment_id="PAY-9001",
            entry_type="payment_allocation",
            total_amount=2169.10,
            interest_applied=1509.00,
            principal_applied=660.10,
            fee_applied=0.00,
            balance_before=219765.73,
            balance_after=219105.63,
        ),
        LedgerEntry(
            entry_id="LED-INIT-02",
            loan_id="LN-1001",
            payment_id="PAY-9002",
            entry_type="payment_allocation",
            total_amount=2248.50,
            interest_applied=1592.87,
            principal_applied=655.63,
            fee_applied=0.00,
            balance_before=219105.63,
            balance_after=218450.00,
        ),
    ]
    db.add_all(ledger_entries)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()

