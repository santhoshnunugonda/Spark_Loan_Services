from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class IntentType(str, Enum):
    EMI_INCREASED = "emi_increased"
    PAYMENT_NOT_UPDATED = "payment_not_updated"
    EMI_DEFERMENT = "emi_deferment"
    LOAN_MODIFICATION = "loan_modification"
    OUTSTANDING_BALANCE = "outstanding_balance"
    LOAN_DOCUMENT_QUERY = "loan_document_query"
    LOAN_IMPROVEMENT = "loan_improvement"
    LOAN_HEALTH_REPORT = "loan_health_report"
    GENERAL_QUERY = "general_query"


class OrchestratorPlan(BaseModel):
    intent: IntentType
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)
    run_customer_loan: bool = True
    run_payment_policy: bool = True
    loan_id: Optional[str] = None
    rag_query: str = ""
    extra_monthly_payment: Optional[float] = None
    lump_sum_payment: Optional[float] = None
    deferment_months: int = 1
    reasoning: str = ""
    used_llm: bool = False


class CustomerRecord(BaseModel):
    customer_id: str
    full_name: str
    email: str
    phone: str
    role: str
    kyc_status: str
    credit_score: int
    monthly_income: float


class LoanRecord(BaseModel):
    loan_id: str
    customer_id: str
    loan_type: str
    principal_amount: float
    interest_rate: float
    previous_interest_rate: Optional[float] = None
    rate_type: str
    tenure_months: int
    remaining_tenure_months: int
    current_emi: float
    previous_emi: Optional[float] = None
    emi_change_reason: Optional[str] = None
    outstanding_balance: float
    next_due_date: date
    deferments_used: int
    missed_payments_count: int
    status: str
    disbursement_date: date
    maturity_date: date


class CustomerLoanOutput(BaseModel):
    customer: CustomerRecord
    loans: list[LoanRecord] = Field(default_factory=list)
    selected_loan: Optional[LoanRecord] = None
    outstanding_summary: dict[str, Any] = Field(default_factory=dict)
    sql_functions_called: list[str] = Field(default_factory=list)


class PaymentRecord(BaseModel):
    payment_id: str
    loan_id: str
    customer_id: str
    transaction_ref: str
    amount: float
    payment_date: datetime
    payment_mode: str
    status: str
    remarks: Optional[str] = None


class ScheduleRecord(BaseModel):
    schedule_id: int
    loan_id: str
    installment_number: int
    due_date: date
    scheduled_emi: float
    principal_component: float
    interest_component: float
    status: str


class PolicyCitation(BaseModel):
    doc_name: str
    page: int = 1
    clause: str = ""
    snippet: str
    score: float = 0.0


class PaymentPolicyOutput(BaseModel):
    payments: list[PaymentRecord] = Field(default_factory=list)
    schedule: list[ScheduleRecord] = Field(default_factory=list)
    unconfirmed_payments: list[PaymentRecord] = Field(default_factory=list)
    policy_passages: list[PolicyCitation] = Field(default_factory=list)
    sql_functions_called: list[str] = Field(default_factory=list)


class ApprovalRequirement(BaseModel):
    recommended_action: Optional[str] = None
    requires_customer_consent: bool = False
    requires_bank_approval: bool = False
    eligible: bool = True
    eligibility_reasons: list[str] = Field(default_factory=list)


class ServicingDecision(BaseModel):
    customer_response: str
    bank_summary: str
    recommendations: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    calculations: dict[str, Any] = Field(default_factory=dict)
    approval: ApprovalRequirement = Field(default_factory=ApprovalRequirement)
    alerts_generated: list[dict[str, Any]] = Field(default_factory=list)
    evidence_citations: list[PolicyCitation] = Field(default_factory=list)
    used_llm: bool = False


class AgentTraceEntry(BaseModel):
    agent: str
    action: str
    details: dict[str, Any] = Field(default_factory=dict)

