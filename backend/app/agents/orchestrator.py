from __future__ import annotations

from app.llm.ollama_client import ollama_client
from app.schemas.agent_contracts import AgentTraceEntry, OrchestratorPlan


def run_orchestrator(
    query: str,
    customer_id: str,
    loan_id_hint: str | None = None,
    history: list[dict] | None = None,
) -> tuple[OrchestratorPlan, AgentTraceEntry]:
    """Agent 01: Understand intent, enforce customer_id context, and select parallel branches."""
    plan = ollama_client.classify_intent(query=query, loan_id_hint=loan_id_hint, history=history)
    trace = AgentTraceEntry(
        agent="01_orchestrator_agent",
        action="classify_and_route",
        details={
            "customer_id": customer_id,
            "intent": plan.intent.value,
            "run_customer_loan": plan.run_customer_loan,
            "run_payment_policy": plan.run_payment_policy,
            "loan_id": plan.loan_id,
            "used_llm": plan.used_llm,
            "reasoning": plan.reasoning,
        },
    )
    return plan, trace

