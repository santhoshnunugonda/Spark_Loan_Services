from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from app.schemas.agent_contracts import (
    ApprovalRequirement,
    CustomerRecord,
    LoanRecord,
    PaymentRecord,
    PolicyCitation,
    ScheduleRecord,
)


def _money(value: Decimal | float | int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def allocate_payment_waterfall(
    outstanding_balance: float,
    annual_rate_pct: float,
    payment_amount: float,
    accrued_fee: float = 0.0,
) -> dict[str, float]:
    """Deterministic Decimal waterfall: Fee -> Accrued Monthly Interest -> Principal."""
    bal = _money(outstanding_balance)
    amt = _money(payment_amount)
    fee_due = _money(accrued_fee)
    monthly_rate = (Decimal(str(annual_rate_pct)) / Decimal("100")) / Decimal("12")
    interest_due = (bal * monthly_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    remaining_pay = amt
    fee_applied = min(remaining_pay, fee_due)
    remaining_pay -= fee_applied

    interest_applied = min(remaining_pay, interest_due)
    remaining_pay -= interest_applied

    principal_applied = min(remaining_pay, bal)
    balance_after = max(Decimal("0.00"), bal - principal_applied)

    return {
        "total_amount": float(amt),
        "fee_applied": float(fee_applied),
        "interest_applied": float(interest_applied),
        "principal_applied": float(principal_applied),
        "balance_before": float(bal),
        "balance_after": float(balance_after),
    }


def generate_full_amortization_schedule(
    balance: float,
    annual_rate_pct: float,
    emi: float,
    max_months: int = 360,
) -> list[dict[str, Any]]:
    """Generate full month-by-month amortization breakdown using Decimal precision."""
    rem = _money(balance)
    r = (Decimal(str(annual_rate_pct)) / Decimal("100")) / Decimal("12")
    pay = _money(emi)
    rows: list[dict[str, Any]] = []

    for m in range(1, max_months + 1):
        if rem <= Decimal("0.00"):
            break
        interest = (rem * r).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if pay <= interest and r > 0:
            break
        principal = min(rem, pay - interest)
        actual_pay = principal + interest
        rem = max(Decimal("0.00"), rem - principal)
        rows.append(
            {
                "month": m,
                "payment": float(actual_pay),
                "principal": float(principal),
                "interest": float(interest),
                "ending_balance": float(rem),
            }
        )
    return rows


def calculate_emi(principal: float, annual_rate_pct: float, tenure_months: int) -> float:
    """Standard deterministic reducing-balance EMI formula."""
    if tenure_months <= 0:
        return round(principal, 2)
    monthly_rate = (annual_rate_pct / 100.0) / 12.0
    if monthly_rate == 0:
        return round(principal / tenure_months, 2)
    factor = (1 + monthly_rate) ** tenure_months
    emi = principal * monthly_rate * factor / (factor - 1)
    return round(emi, 2)


def simulate_amortization(
    balance: float,
    annual_rate_pct: float,
    emi: float,
    extra_monthly: float = 0.0,
    lump_sum: float = 0.0,
    max_months: int = 480,
) -> dict[str, Any]:
    """Simulate exact payoff months & total interest paid."""
    remaining = max(0.0, balance - max(0.0, lump_sum))
    monthly_rate = (annual_rate_pct / 100.0) / 12.0
    total_interest = 0.0
    months = 0
    payment = max(1.0, emi + max(0.0, extra_monthly))

    while remaining > 0.01 and months < max_months:
        interest = remaining * monthly_rate
        if payment <= interest and monthly_rate > 0:
            # Non-amortizing guard
            months = max_months
            break
        principal_paid = min(remaining, payment - interest)
        remaining -= principal_paid
        total_interest += interest
        months += 1

    return {
        "months_to_payoff": months,
        "total_interest_remaining": round(total_interest, 2),
        "monthly_outflow": round(payment, 2),
        "starting_balance_after_lump_sum": round(max(0.0, balance - max(0.0, lump_sum)), 2),
    }


def build_payoff_curve(
    balance: float,
    annual_rate_pct: float,
    emi: float,
    extra_monthly: float = 0.0,
    lump_sum: float = 0.0,
    points_count: int = 16,
) -> list[dict[str, Any]]:
    """Build sampled balance-over-time series for Baseline vs Improved payoff chart."""
    def _series(bal: float, extra: float, lump: float) -> list[float]:
        rem = max(0.0, bal - max(0.0, lump))
        r = (annual_rate_pct / 100.0) / 12.0
        pay = max(1.0, emi + max(0.0, extra))
        vals = [round(rem, 2)]
        for _ in range(480):
            if rem <= 0.01:
                break
            interest = rem * r
            if pay <= interest and r > 0:
                break
            rem = max(0.0, rem - min(rem, pay - interest))
            vals.append(round(rem, 2))
        return vals

    base = _series(balance, 0.0, 0.0)
    imp = _series(balance, extra_monthly, lump_sum)
    max_len = max(len(base), len(imp), 2)
    step = max(1, (max_len - 1) // max(1, points_count - 1))
    indices = list(range(0, max_len, step))
    if indices[-1] != max_len - 1:
        indices.append(max_len - 1)

    return [
        {
            "month": idx,
            "baseline": base[idx] if idx < len(base) else 0.0,
            "improved": imp[idx] if idx < len(imp) else 0.0,
        }
        for idx in indices
    ]


def analyze_emi_change(
    loan: LoanRecord,
    schedule: list[ScheduleRecord],
    citations: list[PolicyCitation],
) -> dict[str, Any]:
    prev_emi = loan.previous_emi if loan.previous_emi is not None else loan.current_emi
    delta = round(loan.current_emi - prev_emi, 2)
    pct_change = round((delta / prev_emi) * 100.0, 2) if prev_emi else 0.0

    prev_rate = loan.previous_interest_rate if loan.previous_interest_rate is not None else loan.interest_rate
    rate_delta = round(loan.interest_rate - prev_rate, 3)

    recalculated_emi = calculate_emi(
        loan.outstanding_balance,
        loan.interest_rate,
        max(1, loan.remaining_tenure_months),
    )

    return {
        "loan_id": loan.loan_id,
        "previous_emi": prev_emi,
        "current_emi": loan.current_emi,
        "emi_delta": delta,
        "emi_pct_change": pct_change,
        "previous_interest_rate": prev_rate,
        "current_interest_rate": loan.interest_rate,
        "rate_delta_pct": rate_delta,
        "verified_recalculated_emi": recalculated_emi,
        "reason": loan.emi_change_reason or "No EMI change recorded on this account.",
        "matching_policy_clauses": [c.clause for c in citations if c.clause],
        "schedule_installments_checked": len(schedule),
    }


def evaluate_deferment_eligibility(
    customer: CustomerRecord,
    loan: LoanRecord,
    requested_months: int = 1,
) -> ApprovalRequirement:
    """Deterministic eligibility check against Policy Clause 7.1."""
    reasons: list[str] = []
    eligible = True

    active_months = loan.tenure_months - loan.remaining_tenure_months
    if active_months < 6:
        eligible = False
        reasons.append(f"Loan active for {active_months} months (minimum 6 months required under Clause 7.1a).")
    if loan.remaining_tenure_months < 6:
        eligible = False
        reasons.append(f"Remaining tenure is {loan.remaining_tenure_months} months (minimum 6 required).")
    if loan.missed_payments_count > 2:
        eligible = False
        reasons.append(f"Missed payments count is {loan.missed_payments_count} (max 2 allowed under Clause 7.1b).")
    if loan.deferments_used >= 2:
        eligible = False
        reasons.append(f"Deferments already used: {loan.deferments_used} (max 2 lifetime under Clause 7.1c).")
    if customer.credit_score < 640:
        eligible = False
        reasons.append(f"Credit score {customer.credit_score} is below 640 threshold (Risk Committee review required under Clause 7.1d).")
    if requested_months < 1 or requested_months > 3:
        eligible = False
        reasons.append("Requested deferment must be between 1 and 3 consecutive months.")

    if eligible:
        reasons.append(
            f"Eligible under Policy Clause 7.1 (credit score {customer.credit_score} >= 640, "
            f"missed payments {loan.missed_payments_count} <= 2, deferments used {loan.deferments_used} < 2)."
        )

    return ApprovalRequirement(
        recommended_action=f"EMI Deferment ({requested_months} month(s)) on {loan.loan_id}" if eligible else "Deferment Escalation / Review",
        requires_customer_consent=True,
        requires_bank_approval=True,
        eligible=eligible,
        eligibility_reasons=reasons,
    )


def evaluate_loan_modification(customer: CustomerRecord, loan: LoanRecord) -> tuple[ApprovalRequirement, dict[str, Any]]:
    max_tenure_map = {"Home Loan": 360, "Auto Loan": 84, "Personal Loan": 60}
    max_tenure = max_tenure_map.get(loan.loan_type, 120)
    can_extend_months = max(0, max_tenure - loan.tenure_months)

    eligible = loan.missed_payments_count == 0 and customer.credit_score >= 700 and can_extend_months >= 6
    reasons: list[str] = []
    if loan.missed_payments_count > 0:
        reasons.append(f"Account has {loan.missed_payments_count} missed payment(s); Clause 9.2 requires 0 overdue installments.")
    if customer.credit_score < 700:
        reasons.append(f"Credit score {customer.credit_score} < 700 threshold under Clause 9.2.")
    if can_extend_months < 6:
        reasons.append(f"Remaining product tenure cap ({max_tenure} mo) leaves only {can_extend_months} mo extension headroom.")
    if eligible:
        reasons.append(f"Eligible under Clause 9.2 to extend remaining tenure up to {min(24, can_extend_months)} additional months.")

    proposed_extension = min(12, can_extend_months) if can_extend_months > 0 else 0
    new_tenure = loan.remaining_tenure_months + proposed_extension
    proposed_emi = calculate_emi(loan.outstanding_balance, loan.interest_rate, new_tenure)
    monthly_relief = round(loan.current_emi - proposed_emi, 2)

    calcs = {
        "current_emi": loan.current_emi,
        "current_remaining_months": loan.remaining_tenure_months,
        "proposed_extension_months": proposed_extension,
        "proposed_new_emi": proposed_emi,
        "estimated_monthly_emi_relief": monthly_relief,
        "product_max_tenure_months": max_tenure,
    }
    approval = ApprovalRequirement(
        recommended_action=f"Tenure Extension (+{proposed_extension} months) on {loan.loan_id}",
        requires_customer_consent=True,
        requires_bank_approval=True,
        eligible=eligible,
        eligibility_reasons=reasons,
    )
    return approval, calcs


def simulate_loan_improvement(
    loan: LoanRecord,
    extra_monthly: Optional[float] = None,
    lump_sum: Optional[float] = None,
) -> dict[str, Any]:
    """Compare baseline vs accelerated monthly vs lump-sum repayment scenarios."""
    baseline = simulate_amortization(
        balance=loan.outstanding_balance,
        annual_rate_pct=loan.interest_rate,
        emi=loan.current_emi,
    )

    extra = extra_monthly if extra_monthly is not None else round(loan.current_emi * 0.15, 2)
    accelerated = simulate_amortization(
        balance=loan.outstanding_balance,
        annual_rate_pct=loan.interest_rate,
        emi=loan.current_emi,
        extra_monthly=extra,
    )

    lump = lump_sum if lump_sum is not None else round(loan.outstanding_balance * 0.10, 2)
    lump_scenario = simulate_amortization(
        balance=loan.outstanding_balance,
        annual_rate_pct=loan.interest_rate,
        emi=loan.current_emi,
        lump_sum=lump,
    )

    prepayment_fee_note = (
        "Zero prepayment penalty (floating-rate loan under Clause 9.1)."
        if loan.rate_type == "floating"
        else "Fixed-rate loan: up to 25% of outstanding principal/year is fee-free under Clause 9.1 (1.5% above 25%)."
    )

    return {
        "loan_id": loan.loan_id,
        "outstanding_balance": loan.outstanding_balance,
        "interest_rate": loan.interest_rate,
        "baseline": baseline,
        "extra_monthly_scenario": {
            **accelerated,
            "extra_monthly_amount": extra,
            "months_saved": max(0, baseline["months_to_payoff"] - accelerated["months_to_payoff"]),
            "interest_saved": round(max(0.0, baseline["total_interest_remaining"] - accelerated["total_interest_remaining"]), 2),
        },
        "lump_sum_scenario": {
            **lump_scenario,
            "lump_sum_amount": lump,
            "months_saved": max(0, baseline["months_to_payoff"] - lump_scenario["months_to_payoff"]),
            "interest_saved": round(max(0.0, baseline["total_interest_remaining"] - lump_scenario["total_interest_remaining"]), 2),
        },
        "prepayment_policy_note": prepayment_fee_note,
    }


def compute_loan_health(
    customer: CustomerRecord,
    loan: LoanRecord,
    payments: list[PaymentRecord],
    schedule: list[ScheduleRecord],
) -> dict[str, Any]:
    unconfirmed = [p for p in payments if p.status in {"pending", "failed", "reversed"}]
    overdue = [s for s in schedule if s.status == "overdue"]

    score = 100
    observations: list[str] = []
    if customer.kyc_status != "verified":
        score -= 15
        observations.append(f"KYC status is '{customer.kyc_status}' (document update required).")
    if loan.missed_payments_count > 0:
        score -= 20 * min(3, loan.missed_payments_count)
        observations.append(f"{loan.missed_payments_count} missed payment(s) recorded on account.")
    if unconfirmed:
        score -= 10
        observations.append(f"{len(unconfirmed)} unconfirmed/failed transaction(s) detected.")
    if overdue:
        score -= 15
        observations.append(f"{len(overdue)} overdue installment(s) in schedule.")

    dti = round((loan.current_emi / customer.monthly_income) * 100.0, 2) if customer.monthly_income > 0 else 0.0
    if dti > 45:
        score -= 10
        observations.append(f"Loan EMI-to-income ratio is {dti}% (>45% threshold).")

    score = max(0, min(100, score))
    rating = "Healthy" if score >= 80 else ("Watchlist" if score >= 60 else "At Risk")

    if not observations:
        observations.append("All payments on time, KYC verified, and amortization on track.")

    return {
        "loan_id": loan.loan_id,
        "health_score": score,
        "health_rating": rating,
        "emi_to_income_pct": dti,
        "kyc_status": customer.kyc_status,
        "unconfirmed_payments_count": len(unconfirmed),
        "missed_payments_count": loan.missed_payments_count,
        "observations": observations,
    }

