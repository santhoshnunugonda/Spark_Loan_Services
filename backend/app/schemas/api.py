from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=150)
    phone: str = Field(default="+1-555-0199", min_length=5, max_length=32)
    password: str = Field(..., min_length=8, max_length=128)
    monthly_income: float = Field(default=5000.0, ge=0.0, le=1_000_000.0)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    customer_id: str
    full_name: str
    role: str


class ChatTurn(BaseModel):
    role: str
    text: str = ""
    intent: Optional[str] = None


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2)
    loan_id: Optional[str] = None
    history: list[ChatTurn] = Field(default_factory=list)


class SimulationRequest(BaseModel):
    extra_monthly_payment: float = Field(default=0.0, ge=0.0)
    lump_sum_payment: float = Field(default=0.0, ge=0.0)


class PaymentCreateRequest(BaseModel):
    amount: Optional[float] = Field(default=None, gt=0.0)
    payment_mode: str = "UPI"


class PaymentSettleRequest(BaseModel):
    provider_ref: Optional[str] = None
    settled: bool = True
    remarks: Optional[str] = None


class LoanCreateRequest(BaseModel):
    customer_id: Optional[str] = None
    loan_type: str = Field(..., min_length=2, max_length=64)
    principal_amount: float = Field(..., gt=0.0, le=50_000_000.0)
    interest_rate: float = Field(..., gt=0.0, le=45.0)
    rate_type: Literal["fixed", "floating"] = "floating"
    tenure_months: int = Field(..., ge=1, le=360)
    disbursement_date: Optional[date] = None


class ChatResponse(BaseModel):
    request_id: str
    intent: str
    loan_id: Optional[str] = None
    customer_response: str
    bank_summary: str
    recommendations: list[str]
    next_steps: list[str]
    calculations: dict[str, Any]
    requires_customer_consent: bool
    requires_bank_approval: bool
    bank_approval_status: str
    evidence_citations: list[dict[str, Any]]
    agent_trace: list[dict[str, Any]]


class ConsentRequest(BaseModel):
    consented: bool = True


class BankDecisionRequest(BaseModel):
    approved: bool
    remarks: Optional[str] = None


class MonitorRunResponse(BaseModel):
    loans_scanned: int
    alerts_created: int
    reports_generated: int
    timestamp: datetime

