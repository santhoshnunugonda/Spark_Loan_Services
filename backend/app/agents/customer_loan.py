from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.db.sql_tools import (
    get_customer_details,
    get_customer_loans,
    get_loan_details,
    get_outstanding_balance,
)
from app.schemas.agent_contracts import AgentTraceEntry, CustomerLoanOutput


def run_customer_loan_agent(
    db: Session,
    customer_id: str,
    loan_id: Optional[str] = None,
) -> tuple[CustomerLoanOutput, AgentTraceEntry]:
    """Agent 02: Controlled SQL retrieval & Pydantic validation for customer and loan records."""
    called: list[str] = []

    customer = get_customer_details(db, customer_id)
    called.append(f"get_customer_details('{customer_id}')")
    if customer is None:
        raise ValueError(f"Authenticated customer '{customer_id}' was not found.")

    loans = get_customer_loans(db, customer_id)
    called.append(f"get_customer_loans('{customer_id}')")

    selected_loan = None
    if loan_id:
        selected_loan = get_loan_details(db, loan_id=loan_id, customer_id=customer_id)
        called.append(f"get_loan_details('{loan_id}', '{customer_id}')")
    if selected_loan is None and loans:
        selected_loan = loans[0]

    outstanding_summary = {}
    if selected_loan is not None:
        summary = get_outstanding_balance(db, loan_id=selected_loan.loan_id, customer_id=customer_id)
        called.append(f"get_outstanding_balance('{selected_loan.loan_id}')")
        if summary:
            outstanding_summary = summary

    output = CustomerLoanOutput(
        customer=customer,
        loans=loans,
        selected_loan=selected_loan,
        outstanding_summary=outstanding_summary,
        sql_functions_called=called,
    )
    trace = AgentTraceEntry(
        agent="02_customer_loan_agent",
        action="controlled_sql_retrieval",
        details={
            "loans_found": len(loans),
            "selected_loan_id": selected_loan.loan_id if selected_loan else None,
            "sql_functions_called": called,
        },
    )
    return output, trace

