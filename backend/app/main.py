from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.agents.calculators import (
    allocate_payment_waterfall,
    build_payoff_curve,
    calculate_emi,
    compute_loan_health,
    generate_full_amortization_schedule,
    simulate_amortization,
)
from app.auth import create_access_token, get_current_user, require_bank_officer
from app.config import settings, validate_runtime_security
from app.db.models import (
    Alert,
    AuditLog,
    Customer,
    EMISchedule,
    IdempotencyRecord,
    LedgerEntry,
    Loan,
    Payment,
    PolicyDocument,
    ServicingRequest,
)
from app.db.seed import hash_password, is_legacy_hash, seed_demo_data, verify_password
from app.db.session import get_db, init_db, session_scope
from app.db.sql_tools import (
    get_customer_details,
    get_customer_loans,
    get_loan_details,
    get_payment_history,
    get_payment_schedule,
)
from app.graph.workflow import loan_servicing_graph
from app.llm.ollama_client import detect_prompt_injection, ollama_client
from app.logging_config import logger, request_id_ctx
from app.rag.vector_store import extract_pages_from_bytes, policy_store
from app.schemas.api import (
    BankDecisionRequest,
    ChatRequest,
    ChatResponse,
    ConsentRequest,
    LoanCreateRequest,
    LoginRequest,
    MonitorRunResponse,
    PaymentCreateRequest,
    PaymentSettleRequest,
    SignupRequest,
    SimulationRequest,
    TokenResponse,
)
from app.services.pdf_report import generate_loan_health_pdf_bytes
from app.services.scheduler import run_periodic_loan_monitoring


_login_failures: dict[str, deque[float]] = defaultdict(deque)


def _prune_login_failures(key: str, now: float) -> deque[float]:
    q = _login_failures[key]
    cutoff = now - settings.login_rate_limit_window_seconds
    while q and q[0] < cutoff:
        q.popleft()
    return q


def _check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    q = _prune_login_failures(key, now)
    if len(q) >= settings.login_rate_limit_max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait and try again.",
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_runtime_security()
    init_db()
    if settings.seed_demo_data or settings.app_env.strip().lower() != "production":
        with session_scope() as db:
            seed_demo_data(db)
    policy_store.ingest_documents()
    yield


app = FastAPI(
    title="Autonomous Loan Servicing Agent API",
    version="1.0.0",
    description="Multi-Agent Loan Servicing Platform (Team Sparx)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_correlation_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(req_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = req_id
        logger.info(f"{request.method} {request.url.path} status={response.status_code} duration_ms={elapsed_ms}")
        return response
    finally:
        request_id_ctx.reset(token)


@app.get("/health")
def health_check():
    chunks = policy_store.ingest_documents()
    return {
        "status": "ok",
        "app_env": settings.app_env,
        "ollama_available": ollama_client.is_available(),
        "ollama_model": settings.ollama_model,
        "database_backend": "postgresql" if "postgresql" in settings.database_url else "sqlite",
        "rag_backend": policy_store.backend_name,
        "indexed_policy_chunks": chunks,
    }


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{normalized_email}"
    _check_login_rate_limit(rate_key)

    user = db.query(Customer).filter(Customer.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _login_failures[rate_key].append(time.monotonic())
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    _login_failures.pop(rate_key, None)
    if is_legacy_hash(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()

    token = create_access_token(user)
    return TokenResponse(
        access_token=token,
        customer_id=user.customer_id,
        full_name=user.full_name,
        role=user.role,
    )


def _next_customer_id(db: Session) -> str:
    existing = {r[0] for r in db.query(Customer.customer_id).all()}
    seq = 103
    while f"CUST-{seq}" in existing:
        seq += 1
    return f"CUST-{seq}"


@app.post("/api/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, request: Request, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")

    client_ip = request.client.host if request.client else "unknown"
    _check_login_rate_limit(f"signup:{client_ip}")

    if db.query(Customer).filter(Customer.email == normalized_email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    cust_id = _next_customer_id(db)
    new_customer = Customer(
        customer_id=cust_id,
        full_name=payload.full_name.strip(),
        email=normalized_email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role="customer",
        kyc_status="pending_renewal",
        credit_score=720,
        monthly_income=round(float(payload.monthly_income), 2),
    )
    db.add(new_customer)
    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=cust_id,
            agent_name="auth_registration",
            action="customer_registered",
            details_json={"email": normalized_email, "role": "customer"},
        )
    )
    db.commit()

    token = create_access_token(new_customer)
    return TokenResponse(
        access_token=token,
        customer_id=new_customer.customer_id,
        full_name=new_customer.full_name,
        role=new_customer.role,
    )


@app.get("/api/auth/me")
def get_me(user: Customer = Depends(get_current_user)):
    return {
        "customer_id": user.customer_id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "kyc_status": user.kyc_status,
        "credit_score": user.credit_score,
        "monthly_income": float(user.monthly_income),
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat_with_agents(
    payload: ChatRequest,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_customer_id = user.customer_id
    if user.role == "bank_officer" and payload.loan_id:
        loan_row = db.query(Loan).filter(Loan.loan_id == payload.loan_id).first()
        if loan_row:
            target_customer_id = loan_row.customer_id
    elif user.role == "bank_officer":
        # Default bank officer demo context to primary customer if querying without a loan_id
        first_cust = db.query(Customer).filter(Customer.role == "customer").first()
        if first_cust:
            target_customer_id = first_cust.customer_id

    request_id = str(uuid.uuid4())
    injection_hits = detect_prompt_injection(payload.query)
    if injection_hits:
        db.add(
            AuditLog(
                audit_id=str(uuid.uuid4()),
                request_id=request_id,
                customer_id=target_customer_id,
                loan_id=payload.loan_id,
                agent_name="security_guardrail",
                action="prompt_injection_flagged",
                details_json={"patterns": injection_hits},
            )
        )
        db.commit()

    result = loan_servicing_graph.invoke(
        {
            "request_id": request_id,
            "customer_id": target_customer_id,
            "loan_id_hint": payload.loan_id,
            "user_query": payload.query,
            "history": [h.model_dump(mode="json") for h in payload.history],
            "db": db,
            "agent_trace": [],
        }
    )

    plan = result["plan"]
    decision = result["servicing_decision"]
    cl_output = result.get("customer_loan_output")
    loan_id = (
        cl_output.selected_loan.loan_id
        if cl_output and cl_output.selected_loan
        else plan.loan_id
    )

    return ChatResponse(
        request_id=request_id,
        intent=plan.intent.value,
        loan_id=loan_id,
        customer_response=decision.customer_response,
        bank_summary=decision.bank_summary,
        recommendations=decision.recommendations,
        next_steps=decision.next_steps,
        calculations=decision.calculations,
        requires_customer_consent=decision.approval.requires_customer_consent,
        requires_bank_approval=decision.approval.requires_bank_approval,
        bank_approval_status=result["bank_approval_status"],
        evidence_citations=[c.model_dump(mode="json") for c in decision.evidence_citations],
        agent_trace=result.get("agent_trace", []),
    )


@app.get("/api/customers")
def list_customers(_officer: Customer = Depends(require_bank_officer), db: Session = Depends(get_db)):
    rows = db.query(Customer).filter(Customer.role == "customer").order_by(Customer.customer_id.asc()).all()
    return [
        {
            "customer_id": c.customer_id,
            "full_name": c.full_name,
            "email": c.email,
            "kyc_status": c.kyc_status,
            "credit_score": c.credit_score,
        }
        for c in rows
    ]


@app.get("/api/loans")
def list_loans(user: Customer = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "bank_officer":
        rows = db.query(Loan).order_by(Loan.loan_id.asc()).all()
        return [get_loan_details(db, r.loan_id).model_dump(mode="json") for r in rows]
    return [l.model_dump(mode="json") for l in get_customer_loans(db, user.customer_id)]


def _next_loan_id(db: Session) -> str:
    existing = {r[0] for r in db.query(Loan.loan_id).all()}
    seq = 3001
    while f"LN-{seq}" in existing:
        seq += 1
    return f"LN-{seq}"


@app.post("/api/loans", status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanCreateRequest,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_customer_id = (
        payload.customer_id.strip()
        if user.role == "bank_officer" and payload.customer_id
        else user.customer_id
    )
    customer = db.query(Customer).filter(Customer.customer_id == target_customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer '{target_customer_id}' not found")

    loan_id = _next_loan_id(db)
    disb_date = payload.disbursement_date or date.today()
    maturity_date = disb_date + timedelta(days=30 * payload.tenure_months)
    emi = calculate_emi(payload.principal_amount, payload.interest_rate, payload.tenure_months)

    new_loan = Loan(
        loan_id=loan_id,
        customer_id=customer.customer_id,
        loan_type=payload.loan_type.strip(),
        principal_amount=round(payload.principal_amount, 2),
        interest_rate=round(payload.interest_rate, 3),
        previous_interest_rate=round(payload.interest_rate, 3),
        rate_type=payload.rate_type,
        tenure_months=payload.tenure_months,
        remaining_tenure_months=payload.tenure_months,
        current_emi=emi,
        previous_emi=emi,
        emi_change_reason=None,
        outstanding_balance=round(payload.principal_amount, 2),
        next_due_date=disb_date + timedelta(days=30),
        deferments_used=0,
        missed_payments_count=0,
        status="active",
        disbursement_date=disb_date,
        maturity_date=maturity_date,
    )
    db.add(new_loan)
    db.flush()

    # Seed initial upcoming EMI schedule installments using exact amortization rows
    sched_rows = generate_full_amortization_schedule(
        balance=payload.principal_amount,
        annual_rate_pct=payload.interest_rate,
        emi=emi,
        max_months=min(3, payload.tenure_months),
    )
    for row in sched_rows:
        db.add(
            EMISchedule(
                loan_id=loan_id,
                installment_number=row["month"],
                due_date=disb_date + timedelta(days=30 * row["month"]),
                scheduled_emi=row["payment"],
                principal_component=row["principal"],
                interest_component=row["interest"],
                status="upcoming",
            )
        )

    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=customer.customer_id,
            loan_id=loan_id,
            agent_name="loan_origination_service",
            action="loan_created",
            details_json={
                "created_by": user.customer_id,
                "loan_type": new_loan.loan_type,
                "principal_amount": float(new_loan.principal_amount),
                "interest_rate": float(new_loan.interest_rate),
                "tenure_months": new_loan.tenure_months,
                "calculated_emi": emi,
            },
        )
    )
    db.commit()
    return get_loan_details(db, loan_id).model_dump(mode="json")


@app.get("/api/loans/{loan_id}")
def get_loan_workspace(
    loan_id: str,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan = get_loan_details(db, loan_id=loan_id, customer_id=owner_filter)
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    customer = get_customer_details(db, loan.customer_id)
    payments = get_payment_history(db, loan.customer_id, loan.loan_id)
    schedule = get_payment_schedule(db, loan.loan_id)
    health = compute_loan_health(customer, loan, payments, schedule) if customer else {}

    return {
        "customer": customer.model_dump(mode="json") if customer else None,
        "loan": loan.model_dump(mode="json"),
        "payments": [p.model_dump(mode="json") for p in payments],
        "schedule": [s.model_dump(mode="json") for s in schedule],
        "health": health,
    }


@app.get("/api/loans/{loan_id}/ledger")
def get_loan_ledger(
    loan_id: str,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan = get_loan_details(db, loan_id=loan_id, customer_id=owner_filter)
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    entries = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.loan_id == loan.loan_id)
        .order_by(LedgerEntry.created_at.desc())
        .all()
    )
    return [
        {
            "entry_id": e.entry_id,
            "loan_id": e.loan_id,
            "payment_id": e.payment_id,
            "entry_type": e.entry_type,
            "total_amount": float(e.total_amount),
            "interest_applied": float(e.interest_applied),
            "principal_applied": float(e.principal_applied),
            "fee_applied": float(e.fee_applied),
            "balance_before": float(e.balance_before),
            "balance_after": float(e.balance_after),
            "created_at": e.created_at.isoformat(),
        }
        for e in entries
    ]


@app.get("/api/loans/{loan_id}/schedule.csv")
def export_amortization_csv(
    loan_id: str,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan = get_loan_details(db, loan_id=loan_id, customer_id=owner_filter)
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    rows = generate_full_amortization_schedule(loan.outstanding_balance, loan.interest_rate, loan.current_emi)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["month", "payment", "principal", "interest", "ending_balance"])
    writer.writeheader()
    writer.writerows(rows)
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="amortization_{loan.loan_id}.csv"'},
    )


@app.get("/api/requests")
def list_servicing_requests(user: Customer = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(ServicingRequest)
    if user.role != "bank_officer":
        query = query.filter(ServicingRequest.customer_id == user.customer_id)
    rows = query.order_by(ServicingRequest.created_at.desc()).limit(30).all()
    return [
        {
            "request_id": r.request_id,
            "customer_id": r.customer_id,
            "loan_id": r.loan_id,
            "intent": r.intent,
            "user_query": r.user_query,
            "customer_response": r.customer_response,
            "bank_summary": r.bank_summary,
            "recommended_action": r.recommended_action,
            "requires_customer_consent": r.requires_customer_consent,
            "customer_consented": r.customer_consented,
            "requires_bank_approval": r.requires_bank_approval,
            "bank_approval_status": r.bank_approval_status,
            "approved_by": r.approved_by,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/requests/{request_id}/consent")
def submit_customer_consent(
    request_id: str,
    payload: ConsentRequest,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.query(ServicingRequest).filter(ServicingRequest.request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Servicing request not found")
    if req.customer_id != user.customer_id:
        raise HTTPException(status_code=403, detail="Only the owning customer can record consent")
    if not req.requires_customer_consent or req.bank_approval_status != "pending_consent":
        raise HTTPException(status_code=409, detail="Request is not awaiting customer consent")

    req.customer_consented = payload.consented
    if payload.consented:
        req.bank_approval_status = "pending_bank" if req.requires_bank_approval else "approved"
    else:
        req.bank_approval_status = "rejected"

    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            request_id=request_id,
            customer_id=req.customer_id,
            loan_id=req.loan_id,
            agent_name="customer_consent_gate",
            action="customer_consent_recorded",
            details_json={"consented": payload.consented, "new_status": req.bank_approval_status},
        )
    )
    db.commit()
    return {"request_id": request_id, "customer_consented": req.customer_consented, "bank_approval_status": req.bank_approval_status}


@app.post("/api/requests/{request_id}/bank-decision")
def submit_bank_decision(
    request_id: str,
    payload: BankDecisionRequest,
    officer: Customer = Depends(require_bank_officer),
    db: Session = Depends(get_db),
):
    req = db.query(ServicingRequest).filter(ServicingRequest.request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Servicing request not found")
    if req.requires_customer_consent and not req.customer_consented and payload.approved:
        raise HTTPException(
            status_code=400,
            detail="Guardrail violation: customer consent is required before bank authorization (Clause 7.3).",
        )
    if not req.requires_bank_approval or req.bank_approval_status != "pending_bank":
        raise HTTPException(status_code=409, detail="Request is not awaiting bank approval")

    req.approved_by = officer.customer_id
    req.bank_approval_status = "approved" if payload.approved else "rejected"

    if payload.approved and req.loan_id:
        loan = db.query(Loan).filter(Loan.loan_id == req.loan_id).first()
        if loan and req.intent == "emi_deferment":
            loan.status = "deferred"
            loan.deferments_used += 1
        elif loan and req.intent == "loan_modification":
            calcs = (req.payload_json or {}).get("calculations", {})
            ext = int(calcs.get("proposed_extension_months", 0))
            new_emi = calcs.get("proposed_new_emi")
            if ext > 0 and new_emi:
                loan.previous_emi = loan.current_emi
                loan.current_emi = float(new_emi)
                loan.remaining_tenure_months += ext
                loan.emi_change_reason = f"Approved tenure modification (+{ext} months) by {officer.customer_id}."

    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            request_id=request_id,
            customer_id=req.customer_id,
            loan_id=req.loan_id,
            agent_name="bank_authorization_gate",
            action="bank_decision_recorded",
            details_json={"approved": payload.approved, "officer": officer.customer_id, "remarks": payload.remarks},
        )
    )
    db.commit()
    return {"request_id": request_id, "bank_approval_status": req.bank_approval_status, "approved_by": req.approved_by}


@app.get("/api/alerts")
def list_alerts(user: Customer = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Alert)
    if user.role != "bank_officer":
        query = query.filter(Alert.customer_id == user.customer_id)
    rows = query.order_by(Alert.is_resolved.asc(), Alert.created_at.desc()).all()
    return [
        {
            "alert_id": a.alert_id,
            "customer_id": a.customer_id,
            "loan_id": a.loan_id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "action_required": a.action_required,
            "is_resolved": a.is_resolved,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@app.post("/api/alerts/{alert_id}/resolve")
def resolve_alert(
    alert_id: str,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if user.role != "bank_officer" and alert.customer_id != user.customer_id:
        raise HTTPException(status_code=403, detail="Access denied")
    alert.is_resolved = True
    db.commit()
    return {"alert_id": alert_id, "is_resolved": True}


@app.post("/api/monitor/run", response_model=MonitorRunResponse)
def trigger_monitoring(_officer: Customer = Depends(require_bank_officer)):
    result = run_periodic_loan_monitoring(generate_pdfs=True)
    return MonitorRunResponse(**result)


@app.get("/api/cron/monitor", response_model=MonitorRunResponse)
def cron_monitoring(authorization: str | None = Header(default=None)):
    """Vercel Cron endpoint for daily loan monitoring without an in-process scheduler."""
    if settings.cron_secret:
        if authorization != f"Bearer {settings.cron_secret}":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid cron authorization")
    elif settings.app_env.strip().lower() == "production":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="CRON_SECRET is not configured")
    result = run_periodic_loan_monitoring(generate_pdfs=False)
    return MonitorRunResponse(**result)


@app.get("/api/reports/{loan_id}/pdf")
def download_loan_report_pdf(
    loan_id: str,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan = get_loan_details(db, loan_id=loan_id, customer_id=owner_filter)
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    customer = get_customer_details(db, loan.customer_id)
    payments = get_payment_history(db, loan.customer_id, loan.loan_id)
    schedule = get_payment_schedule(db, loan.loan_id)
    health = compute_loan_health(customer, loan, payments, schedule)

    filename, pdf_bytes = generate_loan_health_pdf_bytes(customer, loan, payments, health)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/audit-logs")
def get_audit_logs(user: Customer = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(AuditLog)
    if user.role != "bank_officer":
        query = query.filter(AuditLog.customer_id == user.customer_id)
    rows = query.order_by(AuditLog.created_at.desc()).limit(50).all()
    return [
        {
            "audit_id": r.audit_id,
            "request_id": r.request_id,
            "customer_id": r.customer_id,
            "loan_id": r.loan_id,
            "agent_name": r.agent_name,
            "action": r.action,
            "details": r.details_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/loans/{loan_id}/simulate")
def simulate_loan_repayment(
    loan_id: str,
    payload: SimulationRequest,
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan = get_loan_details(db, loan_id=loan_id, customer_id=owner_filter)
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    baseline = simulate_amortization(loan.outstanding_balance, loan.interest_rate, loan.current_emi)
    improved = simulate_amortization(
        loan.outstanding_balance,
        loan.interest_rate,
        loan.current_emi,
        extra_monthly=payload.extra_monthly_payment,
        lump_sum=payload.lump_sum_payment,
    )
    curve = build_payoff_curve(
        loan.outstanding_balance,
        loan.interest_rate,
        loan.current_emi,
        extra_monthly=payload.extra_monthly_payment,
        lump_sum=payload.lump_sum_payment,
    )
    return {
        "loan_id": loan.loan_id,
        "baseline": baseline,
        "improved": improved,
        "months_saved": max(0, baseline["months_to_payoff"] - improved["months_to_payoff"]),
        "interest_saved": round(max(0.0, baseline["total_interest_remaining"] - improved["total_interest_remaining"]), 2),
        "curve": curve,
    }


def _apply_settlement_to_ledger(
    db: Session,
    pay: Payment,
    loan: Loan,
    idempotency_key: str | None = None,
) -> LedgerEntry:
    """Post deterministic Decimal waterfall allocation into ledger_entries and update loan/schedule."""
    allocation = allocate_payment_waterfall(
        outstanding_balance=float(loan.outstanding_balance),
        annual_rate_pct=float(loan.interest_rate),
        payment_amount=float(pay.amount),
    )
    loan.outstanding_balance = allocation["balance_after"]
    pay.status = "confirmed"
    pay.settled_at = datetime.now(timezone.utc)

    next_inst = (
        db.query(EMISchedule)
        .filter(EMISchedule.loan_id == loan.loan_id, EMISchedule.status == "upcoming")
        .order_by(EMISchedule.installment_number.asc())
        .first()
    )
    if next_inst and float(pay.amount) >= float(next_inst.scheduled_emi):
        next_inst.status = "paid"

    entry = LedgerEntry(
        entry_id=str(uuid.uuid4()),
        loan_id=loan.loan_id,
        payment_id=pay.payment_id,
        idempotency_key=idempotency_key,
        entry_type="payment_allocation",
        total_amount=allocation["total_amount"],
        interest_applied=allocation["interest_applied"],
        principal_applied=allocation["principal_applied"],
        fee_applied=allocation["fee_applied"],
        balance_before=allocation["balance_before"],
        balance_after=allocation["balance_after"],
    )
    db.add(entry)
    return entry


@app.post("/api/loans/{loan_id}/pay")
def initiate_loan_payment(
    loan_id: str,
    payload: PaymentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_filter = None if user.role == "bank_officer" else user.customer_id
    loan_row = db.query(Loan).filter(Loan.loan_id == loan_id)
    if owner_filter:
        loan_row = loan_row.filter(Loan.customer_id == owner_filter)
    loan = loan_row.first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")

    pay_amt = round(float(payload.amount or loan.current_emi), 2)
    req_hash = hashlib.sha256(
        json.dumps({"loan_id": loan_id, "amount": pay_amt, "mode": payload.payment_mode}, sort_keys=True).encode("utf-8")
    ).hexdigest()

    if idempotency_key:
        existing = db.query(IdempotencyRecord).filter(IdempotencyRecord.idempotency_key == idempotency_key).first()
        if existing:
            if existing.request_hash != req_hash or existing.customer_id != user.customer_id:
                raise HTTPException(status_code=409, detail="Idempotency-Key reused with different payload")
            return JSONResponse(status_code=existing.response_status, content=existing.response_json)

    pay_id = f"PAY-{uuid.uuid4().hex[:6].upper()}"
    tx_ref = f"{payload.payment_mode.upper()}-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    provider_ref = f"GW-{uuid.uuid4().hex[:10].upper()}"
    db.add(
        Payment(
            payment_id=pay_id,
            loan_id=loan.loan_id,
            customer_id=loan.customer_id,
            transaction_ref=tx_ref,
            provider_ref=provider_ref,
            amount=pay_amt,
            payment_date=datetime.now(timezone.utc),
            payment_mode=payload.payment_mode,
            status="pending_settlement",
            remarks="Payment intent initiated; awaiting settlement callback",
        )
    )
    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=loan.customer_id,
            loan_id=loan.loan_id,
            agent_name="payment_gateway_adapter",
            action="payment_initiated",
            details_json={"payment_id": pay_id, "provider_ref": provider_ref, "amount": pay_amt, "transaction_ref": tx_ref},
        )
    )
    response_body = {
        "payment_id": pay_id,
        "transaction_ref": tx_ref,
        "provider_ref": provider_ref,
        "amount": pay_amt,
        "status": "pending_settlement",
        "outstanding_balance": float(loan.outstanding_balance),
    }
    if idempotency_key:
        db.add(
            IdempotencyRecord(
                idempotency_key=idempotency_key,
                endpoint=f"/api/loans/{loan_id}/pay",
                customer_id=user.customer_id,
                request_hash=req_hash,
                response_status=200,
                response_json=response_body,
            )
        )
    db.commit()
    return response_body


@app.post("/api/payments/{payment_id}/settle")
def settle_payment_callback(
    payment_id: str,
    payload: PaymentSettleRequest,
    x_settlement_signature: str | None = Header(default=None, alias="X-Settlement-Signature"),
    x_sandbox_settle: str | None = Header(default=None, alias="X-Sandbox-Settle"),
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pay = db.query(Payment).filter(Payment.payment_id == payment_id).first()
    if not pay:
        raise HTTPException(status_code=404, detail="Payment not found")
    if user.role != "bank_officer" and pay.customer_id != user.customer_id:
        raise HTTPException(status_code=403, detail="Access denied")
    if pay.status == "confirmed":
        raise HTTPException(status_code=409, detail="Payment is already settled")

    provider_ref = payload.provider_ref or pay.provider_ref or pay.transaction_ref
    expected_sig = hmac.new(
        settings.payment_webhook_secret.encode("utf-8"),
        f"{pay.payment_id}:{provider_ref}:{payload.settled}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    sandbox_allowed = settings.app_env.strip().lower() != "production" and x_sandbox_settle == "true"
    sig_valid = bool(x_settlement_signature and hmac.compare_digest(x_settlement_signature, expected_sig))
    if not sig_valid and not sandbox_allowed:
        raise HTTPException(status_code=403, detail="Invalid or missing settlement HMAC signature")

    loan = db.query(Loan).filter(Loan.loan_id == pay.loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Linked loan not found")

    if not payload.settled:
        pay.status = "failed"
        pay.remarks = payload.remarks or "Gateway settlement declined"
        db.commit()
        return {"payment_id": pay.payment_id, "status": "failed"}

    pay.provider_ref = provider_ref
    pay.remarks = payload.remarks or f"Settled via provider {provider_ref}"
    entry = _apply_settlement_to_ledger(db, pay, loan)

    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.customer_id == pay.customer_id,
            Alert.loan_id == pay.loan_id,
            Alert.alert_type == "payment_unconfirmed",
            Alert.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    for a in open_alerts:
        a.is_resolved = True

    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=pay.customer_id,
            loan_id=pay.loan_id,
            agent_name="settlement_ledger",
            action="payment_settled_and_allocated",
            details_json={
                "payment_id": pay.payment_id,
                "entry_id": entry.entry_id,
                "interest_applied": float(entry.interest_applied),
                "principal_applied": float(entry.principal_applied),
                "balance_after": float(entry.balance_after),
            },
        )
    )
    db.commit()
    return {
        "payment_id": pay.payment_id,
        "status": pay.status,
        "ledger_entry_id": entry.entry_id,
        "interest_applied": float(entry.interest_applied),
        "principal_applied": float(entry.principal_applied),
        "new_outstanding_balance": float(loan.outstanding_balance),
        "alerts_resolved": len(open_alerts),
    }


@app.post("/api/payments/{payment_id}/reconcile")
def reconcile_payment(
    payment_id: str,
    officer: Customer = Depends(require_bank_officer),
    db: Session = Depends(get_db),
):
    pay = db.query(Payment).filter(Payment.payment_id == payment_id).first()
    if not pay:
        raise HTTPException(status_code=404, detail="Payment not found")
    if pay.status == "confirmed":
        raise HTTPException(status_code=409, detail="Payment is already confirmed")
    loan = db.query(Loan).filter(Loan.loan_id == pay.loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Linked loan not found")

    pay.remarks = f"Reconciled by officer {officer.customer_id} ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})"
    entry = _apply_settlement_to_ledger(db, pay, loan)

    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.customer_id == pay.customer_id,
            Alert.loan_id == pay.loan_id,
            Alert.alert_type == "payment_unconfirmed",
            Alert.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    for a in open_alerts:
        a.is_resolved = True

    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=pay.customer_id,
            loan_id=pay.loan_id,
            agent_name="reconciliation_service",
            action="payment_reconciled",
            details_json={"payment_id": pay.payment_id, "officer": officer.customer_id, "entry_id": entry.entry_id},
        )
    )
    db.commit()
    return {
        "payment_id": pay.payment_id,
        "status": pay.status,
        "ledger_entry_id": entry.entry_id,
        "new_outstanding_balance": float(loan.outstanding_balance),
        "alerts_resolved": len(open_alerts),
    }


@app.post("/api/customer/kyc-verify")
def complete_kyc_renewal(
    user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.kyc_status = "verified"
    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.customer_id == user.customer_id,
            Alert.alert_type == "missing_document",
            Alert.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    for a in open_alerts:
        a.is_resolved = True
    db.add(
        AuditLog(
            audit_id=str(uuid.uuid4()),
            customer_id=user.customer_id,
            agent_name="kyc_verification_portal",
            action="kyc_renewed",
            details_json={"kyc_status": "verified", "alerts_resolved": len(open_alerts)},
        )
    )
    db.commit()
    return {"customer_id": user.customer_id, "kyc_status": "verified", "alerts_resolved": len(open_alerts)}


@app.get("/api/documents")
def list_policy_documents(
    _user: Customer = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs_dir = Path(settings.documents_dir)
    items = []
    if docs_dir.exists():
        for p in sorted(docs_dir.iterdir()):
            if p.suffix.lower() in {".txt", ".md", ".pdf", ".docx"}:
                items.append(
                    {
                        "name": p.name,
                        "size_bytes": p.stat().st_size,
                        "type": p.suffix.lower().lstrip("."),
                    }
                )
    for doc in db.query(PolicyDocument).order_by(PolicyDocument.created_at.asc()).all():
        items.append(
            {
                "name": doc.doc_name,
                "size_bytes": doc.size_bytes,
                "type": doc.doc_type,
            }
        )
    return {"documents": items, "indexed_chunks": policy_store.ingest_documents()}


@app.post("/api/documents/upload")
async def upload_policy_document(
    file: UploadFile = File(...),
    _officer: Customer = Depends(require_bank_officer),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".md", ".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Only .txt, .md, .pdf, or .docx documents are supported.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded document cannot be empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded document exceeds max size of {settings.max_upload_bytes // (1024 * 1024)} MiB.",
        )
    if suffix == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Invalid PDF file header.")
    if suffix == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="Invalid DOCX archive header.")
    if suffix in {".txt", ".md"}:
        decoded = content.decode("utf-8", errors="ignore")
        if detect_prompt_injection(decoded):
            raise HTTPException(status_code=400, detail="Uploaded document rejected: suspicious prompt-injection pattern detected.")

    safe_name = Path(file.filename).name
    stored_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    pages = extract_pages_from_bytes(safe_name, content)
    if not pages:
        raise HTTPException(status_code=400, detail="Could not extract readable text from uploaded document.")

    db.add(
        PolicyDocument(
            doc_id=uuid.uuid4().hex,
            doc_name=stored_name,
            doc_type=suffix.lstrip("."),
            size_bytes=len(content),
            pages_json=[[p, text] for p, text in pages],
        )
    )
    db.commit()
    chunks = policy_store.ingest_documents(force=True)
    return {"uploaded": stored_name, "original_filename": safe_name, "indexed_chunks": chunks}


