from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.db.sql_tools import (
    get_customer_loans,
    get_payment_history,
    get_payment_schedule,
    get_unconfirmed_payments,
)
from app.rag.vector_store import policy_store
from app.schemas.agent_contracts import AgentTraceEntry, PaymentPolicyOutput


def run_payment_policy_agent(
    db: Session,
    customer_id: str,
    rag_query: str,
    loan_id: Optional[str] = None,
) -> tuple[PaymentPolicyOutput, AgentTraceEntry]:
    """Agent 03: Controlled SQL payment queries + ChromaDB semantic RAG policy retrieval."""
    called: list[str] = []

    target_loan_id = loan_id
    if not target_loan_id:
        loans = get_customer_loans(db, customer_id)
        if loans:
            target_loan_id = loans[0].loan_id

    payments = get_payment_history(db, customer_id=customer_id, loan_id=target_loan_id)
    called.append(f"get_payment_history('{customer_id}', '{target_loan_id}')")

    unconfirmed = get_unconfirmed_payments(db, customer_id=customer_id, loan_id=target_loan_id)
    called.append(f"get_unconfirmed_payments('{customer_id}', '{target_loan_id}')")

    schedule = get_payment_schedule(db, target_loan_id) if target_loan_id else []
    if target_loan_id:
        called.append(f"get_payment_schedule('{target_loan_id}')")

    citations = policy_store.search(rag_query or "loan servicing policy", top_k=3)

    output = PaymentPolicyOutput(
        payments=payments,
        schedule=schedule,
        unconfirmed_payments=unconfirmed,
        policy_passages=citations,
        sql_functions_called=called,
    )
    trace = AgentTraceEntry(
        agent="03_payment_policy_agent",
        action="sql_and_rag_retrieval",
        details={
            "loan_id": target_loan_id,
            "payments_count": len(payments),
            "unconfirmed_count": len(unconfirmed),
            "schedule_rows": len(schedule),
            "rag_citations_count": len(citations),
            "sql_functions_called": called,
        },
    )
    return output, trace

