from __future__ import annotations

import operator
import uuid
from typing import Annotated, Any, Optional
from typing_extensions import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from sqlalchemy.orm import Session

from app.agents.customer_loan import run_customer_loan_agent
from app.agents.orchestrator import run_orchestrator
from app.agents.payment_policy import run_payment_policy_agent
from app.agents.servicing import run_servicing_agent
from app.db.models import Alert, AuditLog, ServicingRequest
from app.schemas.agent_contracts import (
    CustomerLoanOutput,
    OrchestratorPlan,
    PaymentPolicyOutput,
    ServicingDecision,
)


class LoanServicingState(TypedDict, total=False):
    request_id: str
    customer_id: str
    loan_id_hint: Optional[str]
    user_query: str
    history: list[dict[str, Any]]
    db: Any  # SQLAlchemy Session injected at runtime

    plan: OrchestratorPlan
    customer_loan_output: Optional[CustomerLoanOutput]
    payment_policy_output: Optional[PaymentPolicyOutput]
    servicing_decision: ServicingDecision
    bank_approval_status: str

    agent_trace: Annotated[list[dict[str, Any]], operator.add]


def _orchestrator_node(state: LoanServicingState) -> dict[str, Any]:
    plan, trace = run_orchestrator(
        query=state["user_query"],
        customer_id=state["customer_id"],
        loan_id_hint=state.get("loan_id_hint"),
        history=state.get("history"),
    )
    return {
        "plan": plan,
        "agent_trace": [trace.model_dump(mode="json")],
    }


def _dispatch_branches(state: LoanServicingState) -> list[Send]:
    plan: OrchestratorPlan = state["plan"]
    sends: list[Send] = []
    if plan.run_customer_loan:
        sends.append(Send("customer_loan_agent", state))
    if plan.run_payment_policy:
        sends.append(Send("payment_policy_agent", state))
    if not sends:
        sends.append(Send("servicing_agent", state))
    return sends


def _customer_loan_node(state: LoanServicingState) -> dict[str, Any]:
    db: Session = state["db"]
    plan: OrchestratorPlan = state["plan"]
    output, trace = run_customer_loan_agent(
        db=db,
        customer_id=state["customer_id"],
        loan_id=plan.loan_id,
    )
    return {
        "customer_loan_output": output,
        "agent_trace": [trace.model_dump(mode="json")],
    }


def _payment_policy_node(state: LoanServicingState) -> dict[str, Any]:
    db: Session = state["db"]
    plan: OrchestratorPlan = state["plan"]
    output, trace = run_payment_policy_agent(
        db=db,
        customer_id=state["customer_id"],
        rag_query=plan.rag_query,
        loan_id=plan.loan_id,
    )
    return {
        "payment_policy_output": output,
        "agent_trace": [trace.model_dump(mode="json")],
    }


def _servicing_node(state: LoanServicingState) -> dict[str, Any]:
    decision, trace = run_servicing_agent(
        user_query=state["user_query"],
        plan=state["plan"],
        cl_output=state.get("customer_loan_output"),
        pp_output=state.get("payment_policy_output"),
    )
    return {
        "servicing_decision": decision,
        "agent_trace": [trace.model_dump(mode="json")],
    }


def _respond_and_record_node(state: LoanServicingState) -> dict[str, Any]:
    db: Session = state["db"]
    request_id = state["request_id"]
    plan: OrchestratorPlan = state["plan"]
    decision: ServicingDecision = state["servicing_decision"]
    cl_output = state.get("customer_loan_output")
    loan_id = (
        cl_output.selected_loan.loan_id
        if cl_output and cl_output.selected_loan
        else plan.loan_id
    )

    if decision.approval.requires_customer_consent:
        approval_status = "pending_consent"
    elif decision.approval.requires_bank_approval:
        approval_status = "pending_bank"
    else:
        approval_status = "not_required"

    req_row = ServicingRequest(
        request_id=request_id,
        customer_id=state["customer_id"],
        loan_id=loan_id,
        intent=plan.intent.value,
        user_query=state["user_query"],
        customer_response=decision.customer_response,
        bank_summary=decision.bank_summary,
        recommended_action=decision.approval.recommended_action,
        requires_customer_consent=decision.approval.requires_customer_consent,
        customer_consented=False,
        requires_bank_approval=decision.approval.requires_bank_approval,
        bank_approval_status=approval_status,
        payload_json={
            "calculations": decision.calculations,
            "recommendations": decision.recommendations,
            "next_steps": decision.next_steps,
            "citations": [c.model_dump(mode="json") for c in decision.evidence_citations],
        },
    )
    db.add(req_row)

    for alert_data in decision.alerts_generated:
        db.add(
            Alert(
                alert_id=str(uuid.uuid4()),
                customer_id=state["customer_id"],
                loan_id=loan_id,
                alert_type=alert_data["alert_type"],
                severity=alert_data.get("severity", "warning"),
                title=alert_data["title"],
                message=alert_data["message"],
                action_required=alert_data["action_required"],
                is_resolved=False,
            )
        )

    for entry in state.get("agent_trace", []):
        db.add(
            AuditLog(
                audit_id=str(uuid.uuid4()),
                request_id=request_id,
                customer_id=state["customer_id"],
                loan_id=loan_id,
                agent_name=entry["agent"],
                action=entry["action"],
                details_json=entry.get("details", {}),
            )
        )

    db.commit()
    return {
        "bank_approval_status": approval_status,
        "agent_trace": [
            {
                "agent": "respond_and_record",
                "action": "persist_request_alerts_and_audit",
                "details": {"request_id": request_id, "approval_status": approval_status},
            }
        ],
    }


def build_loan_servicing_graph():
    builder = StateGraph(LoanServicingState)
    builder.add_node("orchestrator_understand", _orchestrator_node)
    builder.add_node("customer_loan_agent", _customer_loan_node)
    builder.add_node("payment_policy_agent", _payment_policy_node)
    builder.add_node("servicing_agent", _servicing_node)
    builder.add_node("respond_and_record", _respond_and_record_node)

    builder.add_edge(START, "orchestrator_understand")
    builder.add_conditional_edges(
        "orchestrator_understand",
        _dispatch_branches,
        ["customer_loan_agent", "payment_policy_agent", "servicing_agent"],
    )
    builder.add_edge("customer_loan_agent", "servicing_agent")
    builder.add_edge("payment_policy_agent", "servicing_agent")
    builder.add_edge("servicing_agent", "respond_and_record")
    builder.add_edge("respond_and_record", END)

    return builder.compile()


loan_servicing_graph = build_loan_servicing_graph()

