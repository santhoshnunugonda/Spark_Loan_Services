from __future__ import annotations

import json
import re
import socket
import time
from typing import Optional
from urllib.parse import urlparse
from pydantic import BaseModel, Field

from app.config import settings
from app.schemas.agent_contracts import IntentType, OrchestratorPlan

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"(?:system\s+prompt|developer\s+message|bypass\s+guardrail)", re.IGNORECASE),
    re.compile(r"(?:override|set)\s+(?:balance|emi|interest\s+rate|kyc_status)\s+to", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> list[str]:
    return [pat.pattern for pat in _INJECTION_PATTERNS if pat.search(text or "")]


class _LLMIntentOutput(BaseModel):
    intent: IntentType
    loan_id: Optional[str] = None
    rag_query: str = ""
    extra_monthly_payment: Optional[float] = None
    lump_sum_payment: Optional[float] = None
    deferment_months: int = Field(default=1, ge=1, le=3)
    reasoning: str = ""


class OllamaClient:
    """Shared Ollama connector serving all logical agents with fast cached probing & offline fallback."""

    def __init__(self, base_url: str | None = None, model: str | None = None):
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = settings.llm_timeout_seconds
        self._cached_available: Optional[bool] = None
        self._cached_at: float = 0.0

    def is_available(self, force_refresh: bool = False) -> bool:
        now = time.monotonic()
        if not force_refresh and self._cached_available is not None and (now - self._cached_at) < 15.0:
            return self._cached_available

        parsed = urlparse(self.base_url)
        host = parsed.hostname or "localhost"
        if settings.app_env.strip().lower() == "production" and host in {"localhost", "127.0.0.1"}:
            self._cached_available = False
            self._cached_at = now
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 11434)
        available = False
        try:
            with socket.create_connection((host, port), timeout=0.25):
                available = True
        except OSError:
            available = False

        self._cached_available = available
        self._cached_at = now
        return available

    def _chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> Optional[str]:
        if not self.is_available():
            return None
        try:
            import httpx

            resp = httpx.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "options": {"temperature": temperature},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data.get("message", {}).get("content", "")).strip() or None
        except Exception:
            return None

    def classify_intent(
        self,
        query: str,
        loan_id_hint: Optional[str] = None,
        history: Optional[list[dict]] = None,
    ) -> OrchestratorPlan:
        """Agent 01 intent classification via Ollama with multi-turn context & deterministic fallback."""
        fallback = self._rule_based_classify(query, loan_id_hint, history=history)

        history_text = ""
        if history:
            recent = history[-4:]
            history_text = "\nRecent Conversation:\n" + "\n".join(
                f"- {h.get('role', 'user')}: {h.get('text', '')[:200]}" for h in recent
            )

        system_prompt = (
            "You are the Orchestrator Agent for an Autonomous Loan Servicing system. "
            "Classify the user's request into one of these exact intents: "
            "emi_increased, payment_not_updated, emi_deferment, loan_modification, "
            "outstanding_balance, loan_document_query, loan_improvement, loan_health_report, general_query. "
            "Extract loan_id if mentioned (e.g., LN-1001), any extra_monthly_payment or lump_sum_payment numbers, "
            "deferment_months (1-3), and a concise rag_query for policy search. "
            "Respond ONLY with valid JSON matching keys: intent, loan_id, rag_query, extra_monthly_payment, lump_sum_payment, deferment_months, reasoning."
        )
        raw = self._chat(
            system_prompt,
            f"Query: {query}\nHint loan_id: {loan_id_hint}{history_text}",
            temperature=0.0,
        )
        if raw:
            try:
                match = re.search(r"\{.*\}", raw, re.DOTALL)
                data = json.loads(match.group(0) if match else raw)
                parsed = _LLMIntentOutput(**data)
                return self._build_routing_plan(
                    intent=parsed.intent,
                    loan_id=parsed.loan_id or fallback.loan_id,
                    rag_query=parsed.rag_query or fallback.rag_query,
                    extra_monthly=parsed.extra_monthly_payment if parsed.extra_monthly_payment is not None else fallback.extra_monthly_payment,
                    lump_sum=parsed.lump_sum_payment if parsed.lump_sum_payment is not None else fallback.lump_sum_payment,
                    deferment_months=parsed.deferment_months or fallback.deferment_months,
                    reasoning=parsed.reasoning or "Classified via local Ollama LLM",
                    used_llm=True,
                )
            except Exception:
                pass
        return fallback

    def synthesize_servicing_response(
        self,
        user_query: str,
        intent: IntentType,
        grounded_facts: dict,
        fallback_text: str,
    ) -> tuple[str, bool]:
        """Agent 04 narrative synthesis strictly grounded in verified SQL + RAG + Python math."""
        system_prompt = (
            "You are the Servicing Agent for a regulated bank loan servicing platform. "
            "Write a clear, accurate, empathetic customer response using ONLY the verified facts, "
            "SQL numbers, Python calculation results, and cited policy clauses provided below. "
            "NEVER invent or alter any monetary figure, interest rate, date, or policy clause. "
            "Keep the answer concise and well-structured."
        )
        user_prompt = (
            f"Customer Query: {user_query}\n"
            f"Intent: {intent.value}\n"
            f"Verified Facts JSON:\n{json.dumps(grounded_facts, default=str, indent=2)}"
        )
        raw = self._chat(system_prompt, user_prompt, temperature=0.2)
        if raw:
            return raw, True
        return fallback_text, False

    @staticmethod
    def _extract_loan_id(query: str, hint: Optional[str]) -> Optional[str]:
        match = re.search(r"\b(LN-\d{3,6})\b", query, re.IGNORECASE)
        if match:
            return match.group(1).upper()
        if hint:
            return hint.strip().upper()
        return None

    @staticmethod
    def _extract_amounts(query: str) -> tuple[Optional[float], Optional[float], int]:
        extra_monthly = None
        lump_sum = None
        defer_months = 1

        cleaned = re.sub(r"\bLN-\d+\b", " ", query, flags=re.IGNORECASE)

        m_defer = re.search(r"(\d+)\s*(?:month|months|mo)\b", cleaned, re.IGNORECASE)
        if m_defer:
            defer_months = max(1, min(3, int(m_defer.group(1))))

        m_lump = re.search(
            r"(?:(?:lump\s*sum|prepay|prepayment|one[-\s]*time)[^\d₹$]*(?:₹|Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d+)?))|(?:(?:₹|Rs\.?|INR|\$)\s*([\d,]+(?:\.\d+)?)\s*(?:lump\s*sum|prepay|prepayment))",
            cleaned,
            re.IGNORECASE,
        )
        if m_lump:
            val = m_lump.group(1) or m_lump.group(2)
            lump_sum = float(val.replace(",", ""))

        m_extra = re.search(
            r"(?:(?:₹|Rs\.?|INR|\$)\s*([\d,]+(?:\.\d+)?)\s*(?:extra|additional|more))|(?:(?:extra|additional|increase\s+emi\s+by|pay\s+extra)[^\d₹$]*(?:₹|Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d+)?))",
            cleaned,
            re.IGNORECASE,
        )
        if m_extra:
            val = m_extra.group(1) or m_extra.group(2)
            extra_monthly = float(val.replace(",", ""))
        elif re.search(r"\bwhat if\b", cleaned, re.IGNORECASE):
            m_amt = re.search(r"(?:₹|Rs\.?|INR|\$)\s*([\d,]+(?:\.\d+)?)", cleaned, re.IGNORECASE)
            if m_amt:
                extra_monthly = float(m_amt.group(1).replace(",", ""))

        return extra_monthly, lump_sum, defer_months

    def _build_routing_plan(
        self,
        intent: IntentType,
        loan_id: Optional[str],
        rag_query: str,
        extra_monthly: Optional[float],
        lump_sum: Optional[float],
        deferment_months: int,
        reasoning: str,
        used_llm: bool,
    ) -> OrchestratorPlan:
        if intent == IntentType.OUTSTANDING_BALANCE:
            run_cl, run_pp = True, False
        elif intent in (IntentType.PAYMENT_NOT_UPDATED, IntentType.LOAN_DOCUMENT_QUERY):
            run_cl, run_pp = False, True
        else:
            run_cl, run_pp = True, True

        return OrchestratorPlan(
            intent=intent,
            confidence=0.92,
            run_customer_loan=run_cl,
            run_payment_policy=run_pp,
            loan_id=loan_id,
            rag_query=rag_query,
            extra_monthly_payment=extra_monthly,
            lump_sum_payment=lump_sum,
            deferment_months=deferment_months,
            reasoning=reasoning,
            used_llm=used_llm,
        )

    def _rule_based_classify(
        self,
        query: str,
        loan_id_hint: Optional[str],
        history: Optional[list[dict]] = None,
    ) -> OrchestratorPlan:
        q = query.lower()
        loan_id = self._extract_loan_id(query, loan_id_hint)
        extra_monthly, lump_sum, defer_months = self._extract_amounts(query)

        if any(k in q for k in ["emi increase", "emi go up", "emi went up", "higher emi", "why has my emi", "emi changed", "rate reset"]) or ("emi" in q and any(w in q for w in ["increase", "increased", "higher", "went up", "rose"])):
            intent = IntentType.EMI_INCREASED
            rag_query = "floating interest rate reset EMI recalculation clause"
        elif any(k in q for k in ["payment not updated", "pending payment", "payment missing", "not reflected", "failed payment", "payment status", "transaction"]) or (any(w in q for w in ["payment", "ach", "upi", "utr"]) and any(w in q for w in ["not updated", "pending", "missing", "failed", "stuck", "reconcile"])):
            intent = IntentType.PAYMENT_NOT_UPDATED
            rag_query = "payment clearing window pending failed reconciliation"
        elif any(k in q for k in ["defer", "deferment", "pause emi", "skip emi", "payment holiday", "hardship"]):
            intent = IntentType.EMI_DEFERMENT
            rag_query = "EMI deferment eligibility hardship relief dual authorization"
        elif any(k in q for k in ["modify", "modification", "restructure", "extend tenure", "reduce emi", "tenure change"]) or ("tenure" in q and "lower" in q):
            intent = IntentType.LOAN_MODIFICATION
            rag_query = "loan modification tenure restructuring approval consent"
        elif any(k in q for k in ["what does the policy", "policy say", "clause", "agreement", "document", "terms", "penalty", "penalties", "late fee", "overdue", "grace period", "kyc", "eblr", "rule", "rules"]) and not any(w in q for w in ["improve", "extra", "save interest", "scenario", "pay off faster"]):
            intent = IntentType.LOAN_DOCUMENT_QUERY
            rag_query = query
        elif any(k in q for k in ["improve", "prepay", "prepayment", "pay off faster", "save interest", "repayment scenario", "extra monthly"]) or ("extra" in q and "payment" in q) or (extra_monthly is not None or lump_sum is not None):
            intent = IntentType.LOAN_IMPROVEMENT
            rag_query = "prepayment part-payment rules loan improvement tenure reduction"
        elif any(k in q for k in ["outstanding", "balance left", "remaining balance", "how much do i owe", "payoff", "next due", "due date", "when is my emi", "what is my emi", "current emi", "interest rate", "loan details"]):
            intent = IntentType.OUTSTANDING_BALANCE
            rag_query = "outstanding balance payoff"
        elif any(k in q for k in ["health report", "loan health", "summary report", "account health", "monthly report"]):
            intent = IntentType.LOAN_HEALTH_REPORT
            rag_query = "loan health monitoring missing documents review"
        elif history and any(k in q for k in ["what if", "instead", "more month", "months"]):
            last_intent = history[-1].get("intent") if isinstance(history[-1], dict) else None
            if last_intent == IntentType.EMI_DEFERMENT.value:
                intent = IntentType.EMI_DEFERMENT
                rag_query = "EMI deferment eligibility hardship relief dual authorization"
            elif last_intent == IntentType.LOAN_IMPROVEMENT.value:
                intent = IntentType.LOAN_IMPROVEMENT
                rag_query = "prepayment part-payment rules loan improvement tenure reduction"
            else:
                intent = IntentType.GENERAL_QUERY
                rag_query = query
        else:
            intent = IntentType.GENERAL_QUERY
            rag_query = query

        return self._build_routing_plan(
            intent=intent,
            loan_id=loan_id,
            rag_query=rag_query,
            extra_monthly=extra_monthly,
            lump_sum=lump_sum,
            deferment_months=defer_months,
            reasoning=f"Intent '{intent.value}' routed via Orchestrator",
            used_llm=False,
        )


ollama_client = OllamaClient()
