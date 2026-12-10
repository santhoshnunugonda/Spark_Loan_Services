from __future__ import annotations

from typing import Any, Optional

from app.agents.calculators import (
    analyze_emi_change,
    compute_loan_health,
    evaluate_deferment_eligibility,
    evaluate_loan_modification,
    simulate_loan_improvement,
)
from app.llm.ollama_client import ollama_client
from app.schemas.agent_contracts import (
    AgentTraceEntry,
    ApprovalRequirement,
    CustomerLoanOutput,
    IntentType,
    OrchestratorPlan,
    PaymentPolicyOutput,
    PolicyCitation,
    ServicingDecision,
)


def run_servicing_agent(
    user_query: str,
    plan: OrchestratorPlan,
    cl_output: Optional[CustomerLoanOutput],
    pp_output: Optional[PaymentPolicyOutput],
) -> tuple[ServicingDecision, AgentTraceEntry]:
    """Agent 04: Join verified SQL + RAG evidence, run deterministic calculators, and enforce consent/approval rules."""
    intent = plan.intent
    customer = cl_output.customer if cl_output else None
    loan = cl_output.selected_loan if cl_output else None
    loans = cl_output.loans if cl_output else []
    payments = pp_output.payments if pp_output else []
    schedule = pp_output.schedule if pp_output else []
    unconfirmed = pp_output.unconfirmed_payments if pp_output else []
    citations: list[PolicyCitation] = pp_output.policy_passages if pp_output else []

    calculations: dict[str, Any] = {}
    recommendations: list[str] = []
    next_steps: list[str] = []
    alerts_generated: list[dict[str, Any]] = []
    approval = ApprovalRequirement()

    if intent == IntentType.EMI_INCREASED and loan:
        calculations = analyze_emi_change(loan, schedule, citations)
        delta = calculations["emi_delta"]
        fallback_text = (
            f"Your {loan.loan_type} ({loan.loan_id}) EMI changed from ₹{calculations['previous_emi']:,.2f} "
            f"to ₹{calculations['current_emi']:,.2f} (+₹{delta:,.2f}, {calculations['emi_pct_change']}%). "
            f"Verified reason: {calculations['reason']}"
        )
        recommendations.append("Review whether a part-prepayment or tenure adjustment helps offset the higher EMI.")
        next_steps.append("Inspect the latest repayment schedule and Policy Clause 4.2 notification terms.")
        bank_summary = f"EMI increase verified on {loan.loan_id}: ₹{calculations['previous_emi']:,.2f} -> ₹{calculations['current_emi']:,.2f} due to rate {calculations['previous_interest_rate']}% -> {calculations['current_interest_rate']}%."

    elif intent == IntentType.PAYMENT_NOT_UPDATED:
        calculations = {
            "total_recent_payments": len(payments),
            "unconfirmed_payments": [p.model_dump(mode="json") for p in unconfirmed],
            "latest_confirmed": next((p.model_dump(mode="json") for p in payments if p.status == "confirmed"), None),
        }
        if unconfirmed:
            p0 = unconfirmed[0]
            fallback_text = (
                f"We found an unconfirmed transaction {p0.transaction_ref} for ₹{p0.amount:,.2f} "
                f"via {p0.payment_mode} with status '{p0.status}'. Note: {p0.remarks or 'Clearing under review.'} "
                f"Per Policy Clause 11.1, ACH/AutoDebit settlements take 1-2 business days and pending transactions beyond 48 hours trigger reconciliation."
            )
            recommendations.append(f"Escalate transaction {p0.transaction_ref} for payment gateway reconciliation.")
            next_steps.append("Retain your transaction reference; a reconciliation alert has been logged for the Servicing Team.")
            alerts_generated.append(
                {
                    "alert_type": "payment_unconfirmed",
                    "severity": "warning",
                    "title": f"Unconfirmed Payment {p0.transaction_ref}",
                    "message": f"Transaction {p0.transaction_ref} (₹{p0.amount:,.2f}) is in '{p0.status}' status.",
                    "action_required": "Payment-status alert",
                }
            )
            bank_summary = f"Unconfirmed payment {p0.transaction_ref} (₹{p0.amount:,.2f}, status={p0.status}) flagged for reconciliation."
        else:
            fallback_text = "All recent payments on your account are confirmed and reconciled."
            next_steps.append("No reconciliation action needed.")
            bank_summary = "Payment check completed: all recent transactions are confirmed."

    elif intent == IntentType.EMI_DEFERMENT and customer and loan:
        approval = evaluate_deferment_eligibility(customer, loan, requested_months=plan.deferment_months)
        calculations = {
            "loan_id": loan.loan_id,
            "requested_deferment_months": plan.deferment_months,
            "current_emi": loan.current_emi,
            "outstanding_balance": loan.outstanding_balance,
            "deferments_used": loan.deferments_used,
            "missed_payments_count": loan.missed_payments_count,
            "eligible": approval.eligible,
            "eligibility_reasons": approval.eligibility_reasons,
        }
        if approval.eligible:
            fallback_text = (
                f"Your {loan.loan_type} ({loan.loan_id}) meets the Policy Clause 7.1 criteria for a {plan.deferment_months}-month EMI deferment. "
                f"Under Clause 7.2, interest continues to accrue during the pause. Under Clause 7.3, this change requires BOTH your explicit consent and Bank Officer approval before taking effect."
            )
            recommendations.append("Confirm customer consent below to submit this deferment request to the Bank Officer queue.")
            next_steps = [
                "Step 1: Review interest accrual note and click 'Give Customer Consent'.",
                "Step 2: Bank Officer reviews and authorizes the deferment.",
            ]
        else:
            fallback_text = (
                f"Your {loan.loan_type} ({loan.loan_id}) does not automatically qualify for standard deferment: "
                + " ".join(approval.eligibility_reasons)
            )
            recommendations.append("Route request for special Bank Risk Committee review.")
            next_steps.append("Submit consent if you still wish to escalate this hardship request to a Bank Officer.")
        bank_summary = (
            f"EMI Deferment ({plan.deferment_months} mo) requested for {loan.loan_id}; "
            f"eligible={approval.eligible}. Awaiting customer consent + bank authorization."
        )

    elif intent == IntentType.LOAN_MODIFICATION and customer and loan:
        approval, mod_calcs = evaluate_loan_modification(customer, loan)
        calculations = mod_calcs
        calculations["eligible"] = approval.eligible
        calculations["eligibility_reasons"] = approval.eligibility_reasons
        fallback_text = (
            f"Loan modification simulation for {loan.loan_id}: extending remaining tenure by {mod_calcs['proposed_extension_months']} months "
            f"(to {loan.remaining_tenure_months + mod_calcs['proposed_extension_months']} months) would lower your EMI from "
            f"₹{mod_calcs['current_emi']:,.2f} to ₹{mod_calcs['proposed_new_emi']:,.2f} (saving ₹{mod_calcs['estimated_monthly_emi_relief']:,.2f}/month). "
            f"Eligibility: {'Eligible' if approval.eligible else 'Requires Bank Review'}. Customer consent and bank authorization are required."
        )
        recommendations.append("Compare monthly cashflow relief against slightly higher lifetime interest.")
        next_steps = [
            "Confirm customer consent to lock the modification proposal.",
            "Bank Officer reviews and approves the modified schedule.",
        ]
        bank_summary = (
            f"Loan modification evaluated for {loan.loan_id}: proposed EMI ₹{mod_calcs['proposed_new_emi']:,.2f} "
            f"(+{mod_calcs['proposed_extension_months']} mo). Eligible={approval.eligible}."
        )

    elif intent == IntentType.OUTSTANDING_BALANCE and loan:
        total_balance = round(sum(l.outstanding_balance for l in loans), 2)
        calculations = {
            "selected_loan": cl_output.outstanding_summary if cl_output else {},
            "all_loans_total_outstanding": total_balance,
            "active_loans_count": len(loans),
        }
        fallback_text = (
            f"Your {loan.loan_type} ({loan.loan_id}) has an outstanding balance of ₹{loan.outstanding_balance:,.2f} "
            f"at {loan.interest_rate}% p.a., with {loan.remaining_tenure_months} installments remaining and next EMI of "
            f"₹{loan.current_emi:,.2f} due on {loan.next_due_date.isoformat()}. Total balance across all {len(loans)} loan(s): ₹{total_balance:,.2f}."
        )
        recommendations.append("Ask for a loan improvement simulation to see how extra payments reduce total interest.")
        next_steps.append(f"Ensure funds are available before {loan.next_due_date.isoformat()}.")
        bank_summary = f"Balance inquiry served for {loan.loan_id}: outstanding=₹{loan.outstanding_balance:,.2f}."

    elif intent == IntentType.LOAN_IMPROVEMENT and loan:
        calculations = simulate_loan_improvement(
            loan,
            extra_monthly=plan.extra_monthly_payment,
            lump_sum=plan.lump_sum_payment,
        )
        ex = calculations["extra_monthly_scenario"]
        lp = calculations["lump_sum_scenario"]
        fallback_text = (
            f"Repayment improvement options for {loan.loan_id} (balance ₹{loan.outstanding_balance:,.2f} at {loan.interest_rate}%): "
            f"(1) Adding ₹{ex['extra_monthly_amount']:,.2f}/month pays off the loan {ex['months_saved']} months earlier and saves ₹{ex['interest_saved']:,.2f} in interest. "
            f"(2) A one-time ₹{lp['lump_sum_amount']:,.2f} lump-sum prepayment pays it off {lp['months_saved']} months earlier and saves ₹{lp['interest_saved']:,.2f} in interest. "
            f"{calculations['prepayment_policy_note']}"
        )
        recommendations.append(f"Option A: Extra ₹{ex['extra_monthly_amount']:,.2f}/mo saves ₹{ex['interest_saved']:,.2f} interest.")
        recommendations.append(f"Option B: Lump sum ₹{lp['lump_sum_amount']:,.2f} saves ₹{lp['interest_saved']:,.2f} interest.")
        next_steps.append("Select your preferred prepayment option from the dashboard or chat with a specific amount.")
        bank_summary = f"Loan improvement scenarios calculated for {loan.loan_id}: extra monthly saves ₹{ex['interest_saved']:,.2f}; lump sum saves ₹{lp['interest_saved']:,.2f}."

    elif intent == IntentType.LOAN_HEALTH_REPORT and customer and loan:
        calculations = compute_loan_health(customer, loan, payments, schedule)
        fallback_text = (
            f"Loan Health Summary for {loan.loan_id}: Score {calculations['health_score']}/100 ({calculations['health_rating']}). "
            f"EMI-to-income ratio: {calculations['emi_to_income_pct']}%, KYC: {calculations['kyc_status']}. "
            f"Key observations: {'; '.join(calculations['observations'])}"
        )
        recommendations.extend(calculations["observations"])
        next_steps.append("Download the full PDF Loan Health Report from the Reports tab.")
        bank_summary = f"Health check for {loan.loan_id}: {calculations['health_score']}/100 ({calculations['health_rating']})."

    elif intent == IntentType.LOAN_DOCUMENT_QUERY:
        calculations = {"citations_count": len(citations)}
        if citations:
            top = citations[0]
            fallback_text = (
                f"According to {top.doc_name} (Page {top.page}, {top.clause}): {top.snippet}"
            )
            next_steps.append("Review the cited policy clauses in the evidence panel.")
        else:
            fallback_text = "No matching policy passage was found in the indexed documents."
        bank_summary = f"Document RAG query returned {len(citations)} passage(s)."

    elif intent in {
        IntentType.EMI_INCREASED,
        IntentType.EMI_DEFERMENT,
        IntentType.LOAN_MODIFICATION,
        IntentType.OUTSTANDING_BALANCE,
        IntentType.LOAN_IMPROVEMENT,
        IntentType.LOAN_HEALTH_REPORT,
    } and not loan:
        calculations = {
            "customer_id": customer.customer_id if customer else None,
            "loans_count": len(loans),
        }
        fallback_text = (
            "No active loan account is linked to your profile yet. "
            "Open the 'Loan, Ledger & Sim' tab and click 'Add New Loan' to originate a loan first—then I can run EMI diagnostics, balance checks, deferment eligibility, and prepayment simulations."
        )
        recommendations.append("Create your first loan under 'Loan, Ledger & Sim' → 'Add New Loan'.")
        next_steps.append("Once a loan is created, ask any Servicing Conversation question.")
        bank_summary = f"No loans on profile for {customer.customer_id if customer else 'unknown'} during '{intent.value}' query."

    else:
        calculations = {
            "customer_id": customer.customer_id if customer else None,
            "loans_count": len(loans),
        }
        if citations and any(len(w) >= 4 for w in user_query.lower().split()):
            top = citations[0]
            fallback_text = (
                f"Based on {top.doc_name} (Page {top.page}, {top.clause}): {top.snippet}"
            )
            if loan:
                fallback_text += (
                    f"\n\nYour active {loan.loan_type} ({loan.loan_id}) currently has balance ₹{loan.outstanding_balance:,.2f} "
                    f"and EMI ₹{loan.current_emi:,.2f} (next due {loan.next_due_date.isoformat()})."
                )
            next_steps.append("Ask a specific follow-up or review the cited policy passages on the right.")
        elif loan:
            fallback_text = (
                f"Hello {customer.full_name if customer else ''}! Your primary {loan.loan_type} ({loan.loan_id}) "
                f"has an outstanding balance of ₹{loan.outstanding_balance:,.2f}, current EMI ₹{loan.current_emi:,.2f}, "
                f"interest rate {loan.interest_rate}% p.a., and next due date {loan.next_due_date.isoformat()}. "
                f"You can ask about EMI changes, payment status, deferments, loan modifications, prepayment savings, or policy clauses."
            )
        else:
            fallback_text = (
                f"Hello {customer.full_name if customer else ''}! You currently have no active loans on your profile. "
                "Go to 'Loan, Ledger & Sim' → 'Add New Loan' to create a loan, or ask me any loan servicing policy question."
            )
        bank_summary = f"General servicing query handled for {customer.customer_id if customer else 'unknown'}."

    grounded_facts = {
        "customer": customer.model_dump(mode="json") if customer else None,
        "selected_loan": loan.model_dump(mode="json") if loan else None,
        "calculations": calculations,
        "policy_citations": [c.model_dump(mode="json") for c in citations],
        "approval_required": approval.requires_customer_consent or approval.requires_bank_approval,
    }
    customer_response, used_llm = ollama_client.synthesize_servicing_response(
        user_query=user_query,
        intent=intent,
        grounded_facts=grounded_facts,
        fallback_text=fallback_text,
    )

    decision = ServicingDecision(
        customer_response=customer_response,
        bank_summary=bank_summary,
        recommendations=recommendations,
        next_steps=next_steps,
        calculations=calculations,
        approval=approval,
        alerts_generated=alerts_generated,
        evidence_citations=citations,
        used_llm=used_llm,
    )
    trace = AgentTraceEntry(
        agent="04_servicing_agent",
        action="evaluate_and_synthesize",
        details={
            "intent": intent.value,
            "requires_customer_consent": approval.requires_customer_consent,
            "requires_bank_approval": approval.requires_bank_approval,
            "citations_used": len(citations),
            "used_llm": used_llm,
        },
    )
    return decision, trace

