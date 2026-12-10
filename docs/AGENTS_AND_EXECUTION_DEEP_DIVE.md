# Autonomous Loan Servicing — 4 Agents, Prompts, Communication & Execution Deep Dive

Exact technical reference of what each agent does, every function called, verbatim LLM prompts, inter-agent data contracts, and the step-by-step execution flow at runtime.

---

## 1. End-to-End Execution Flow (When `POST /api/chat` Runs)

```text
React UI (ChatView.jsx)
  │  POST /api/chat { query, loan_id?, history[] } + Bearer JWT
  ▼
FastAPI (backend/app/main.py :: chat_with_agents)
  ├─ 1. Request middleware assigns X-Request-ID & logs latency (logging_config.py)
  ├─ 2. get_current_user() decodes JWT -> resolves Customer row
  ├─ 3. Resolves target_customer_id (customer uses own ID; bank_officer uses loan's owner or 1st customer)
  ├─ 4. detect_prompt_injection(payload.query) -> logs AuditLog("prompt_injection_flagged") if matched
  └─ 5. Invokes LangGraph: loan_servicing_graph.invoke(initial_state)
          │
          ▼
     [Node 1] orchestrator_understand  ──► Agent 01 (run_orchestrator)
          │                                Writes: state["plan"], appends trace
          ▼
     [Router] _dispatch_branches (LangGraph Send API)
          ├── if plan.run_customer_loan  ──► [Node 2a] customer_loan_agent  ──► Agent 02 (parallel)
          └── if plan.run_payment_policy ──► [Node 2b] payment_policy_agent ──► Agent 03 (parallel)
          │
          ▼ (Fan-In Join)
     [Node 3] servicing_agent          ──► Agent 04 (run_servicing_agent)
          │                                Runs Python calculators + Ollama synthesis
          │                                Writes: state["servicing_decision"], appends trace
          ▼
     [Node 4] respond_and_record       ──► Persists ServicingRequest, Alerts, AuditLogs to SQL
          │                                Sets state["bank_approval_status"]
          ▼
     Returns ChatResponse JSON to React UI
```

---

## 2. How the 4 Agents Communicate

Agents **never pass raw unstructured text or unchecked SQL between each other**. Communication happens strictly through a shared LangGraph state (`LoanServicingState`) backed by **Pydantic v2** contracts in `backend/app/schemas/agent_contracts.py`:

### Shared Graph State (`backend/app/graph/workflow.py :: LoanServicingState`)
| Field | Type | Producer → Consumer |
|---|---|---|
| `request_id`, `customer_id`, `loan_id_hint`, `user_query`, `history`, `db` | primitives / Session | FastAPI → All nodes |
| `plan` | `OrchestratorPlan` | Agent 01 → Router, Agent 02, Agent 03, Agent 04, Persistence |
| `customer_loan_output` | `Optional[CustomerLoanOutput]` | Agent 02 → Agent 04, Persistence |
| `payment_policy_output` | `Optional[PaymentPolicyOutput]` | Agent 03 → Agent 04 |
| `servicing_decision` | `ServicingDecision` | Agent 04 → Persistence, FastAPI `ChatResponse` |
| `bank_approval_status` | `str` | Persistence → FastAPI `ChatResponse` |
| `agent_trace` | `Annotated[list[dict], operator.add]` | **All nodes** (reducer safely merges parallel branch traces without race conditions) |

### Routing Matrix (`_build_routing_plan` in `ollama_client.py`)
| Intent (`IntentType`) | Agent 02 (`Customer & Loan`) | Agent 03 (`Payment & Policy`) | Agent 04 (`Servicing`) |
|---|---|---|---|
| `outstanding_balance` | **Runs** | Skipped | **Runs** |
| `payment_not_updated` | Skipped | **Runs** | **Runs** |
| `loan_document_query` | Skipped | **Runs** | **Runs** |
| `emi_increased`, `emi_deferment`, `loan_modification`, `loan_improvement`, `loan_health_report`, `general_query` | **Runs (Parallel)** | **Runs (Parallel)** | **Runs** |

---

## 3. Detailed Breakdown of All 4 Agents & Their Functions

### Agent 01 — Orchestrator Agent (`backend/app/agents/orchestrator.py`)
- **Entry Function**: `run_orchestrator(query, customer_id, loan_id_hint=None, history=None) -> tuple[OrchestratorPlan, AgentTraceEntry]`
- **What it does**:
  1. Calls `ollama_client.classify_intent(...)` to determine intent, extract entities (`loan_id` like `LN-1001`, `extra_monthly_payment`, `lump_sum_payment`, `deferment_months`), and build a concise `rag_query`.
  2. Sets boolean routing flags (`run_customer_loan`, `run_payment_policy`).
  3. Emits `AgentTraceEntry(agent="01_orchestrator_agent", action="classify_and_route", details={...})`.
- **How Ollama + Fallback works (`ollama_client.py`)**:
  - `is_available()` runs a `0.25s` TCP socket check to `OLLAMA_BASE_URL` (cached for `15s`).
  - If Ollama is online: invokes `ChatOllama(model="llama3:8b", temperature=0.0)`, extracts JSON via regex, validates against `_LLMIntentOutput`, and merges with rule-based entity extraction.
  - If Ollama is offline or JSON fails: `_rule_based_classify()` matches intent keywords, parses amounts (`_extract_amounts` strips `LN-\d+` first so loan IDs aren't mistaken for dollar amounts), and checks `history[-1]["intent"]` for follow-ups like `"What if $350?"`.

---

### Agent 02 — Customer & Loan Agent (`backend/app/agents/customer_loan.py`)
- **Entry Function**: `run_customer_loan_agent(db, customer_id, loan_id=None) -> tuple[CustomerLoanOutput, AgentTraceEntry]`
- **Design Rule**: **Does NOT use an LLM to generate SQL.** Only invokes 4 whitelisted Python functions from `backend/app/db/sql_tools.py`, enforcing `customer_id` ownership:
  1. `get_customer_details(db, customer_id)` → Returns `CustomerRecord` (profile, KYC status, credit score, monthly income). Raises `ValueError` if missing.
  2. `get_customer_loans(db, customer_id)` → Returns `list[LoanRecord]` ordered by `loan_id`.
  3. `get_loan_details(db, loan_id, customer_id)` → Fetches requested loan scoped to `customer_id`; falls back to `loans[0]` if omitted/unmatched.
  4. `get_outstanding_balance(db, loan_id, customer_id)` → Returns exact balance summary dict (`outstanding_balance`, `principal_amount`, `current_emi`, `interest_rate`, `remaining_tenure_months`, `next_due_date`).
- **Output**: `CustomerLoanOutput(customer, loans, selected_loan, outstanding_summary, sql_functions_called)` + `AgentTraceEntry`.

---

### Agent 03 — Payment & Policy Agent (`backend/app/agents/payment_policy.py`)
- **Entry Function**: `run_payment_policy_agent(db, customer_id, rag_query, loan_id=None) -> tuple[PaymentPolicyOutput, AgentTraceEntry]`
- **What it does** (dual SQL + RAG retrieval):
  1. Resolves `target_loan_id` (uses `loan_id`, or queries `get_customer_loans(db, customer_id)` for the first loan).
  2. **Controlled Payment SQL (`sql_tools.py`)**:
     - `get_payment_history(db, customer_id, loan_id, limit=20)` → Last 20 transactions (`PaymentRecord`).
     - `get_unconfirmed_payments(db, customer_id, loan_id)` → Filters `status IN ('pending', 'failed', 'reversed')`.
     - `get_payment_schedule(db, loan_id)` → Ordered `EMISchedule` installments (`ScheduleRecord`).
  3. **Policy RAG (`backend/app/rag/vector_store.py :: policy_store.search`)**:
     - Ingestion (`ingest_documents()`): Reads `.txt`, `.md`, `.pdf` (via PyMuPDF `fitz`), and `.docx` (via `python-docx`) from `documents/`, splits by page markers and `RecursiveCharacterTextSplitter(chunk_size=550, chunk_overlap=80)`, tags each chunk with `doc_name`, `page`, and extracted `clause`.
     - Retrieval (`search(rag_query, top_k=3)`): Queries ChromaDB (`SentenceTransformer` embeddings) if initialized; otherwise computes normalized **TF-cosine similarity** in memory and returns top 3 `PolicyCitation(doc_name, page, clause, snippet, score)`.
- **Output**: `PaymentPolicyOutput(payments, schedule, unconfirmed_payments, policy_passages, sql_functions_called)` + `AgentTraceEntry`.

---

### Agent 04 — Servicing Agent (`backend/app/agents/servicing.py` + `calculators.py`)
- **Entry Function**: `run_servicing_agent(user_query, plan, cl_output, pp_output) -> tuple[ServicingDecision, AgentTraceEntry]`
- **Design Rule**: **All financial numbers and eligibility decisions are computed deterministically in Python (`calculators.py`); the LLM only formats the verified facts into prose.**
- **Intent-to-Calculator Dispatch**:
  - `emi_increased` → `analyze_emi_change(loan, schedule, citations)`: computes `emi_delta`, `emi_pct_change`, `rate_delta_pct`, and verifies reducing-balance EMI via `calculate_emi()`.
  - `payment_not_updated` → inspects `unconfirmed_payments`; if found, generates an `alerts_generated` payload (`payment_unconfirmed`, `warning`) and cites Clause 11.1.
  - `emi_deferment` → `evaluate_deferment_eligibility(customer, loan, requested_months)`: checks Policy Clause 7.1 (`>=6` mo active, `>=6` mo remaining, `<=2` missed payments, `<2` deferments used, `credit_score >= 640`, `1–3` months). Sets `requires_customer_consent=True` and `requires_bank_approval=True` (Clause 7.3).
  - `loan_modification` → `evaluate_loan_modification(customer, loan)`: checks Clause 9.2 (`0` missed payments, `credit_score >= 700`, product max tenure cap: Home `360`, Auto `84`, Personal `60`), simulates `+12` mo extension via `calculate_emi()`, sets `requires_customer_consent=True` and `requires_bank_approval=True`.
  - `outstanding_balance` → sums `outstanding_balance` across `loans` and returns `outstanding_summary`.
  - `loan_improvement` → `simulate_loan_improvement(loan, extra_monthly, lump_sum)`: calls `simulate_amortization()` for Baseline vs Extra Monthly (default `+15%` EMI) vs Lump Sum (default `10%` balance), returning `months_saved`, `interest_saved`, and Clause 9.1 prepayment fee rules.
  - `loan_health_report` → `compute_loan_health(customer, loan, payments, schedule)`: starts at `100`, deducts `-15` non-verified KYC, `-20 * min(3, missed)`, `-10` unconfirmed payments, `-15` overdue schedule rows, `-10` if `EMI/income > 45%`; assigns `Healthy` (`>=80`), `Watchlist` (`>=60`), or `At Risk` (`<60`).
  - `loan_document_query` / `general_query` → surfaces top RAG `PolicyCitation` or account summary.
- **Grounded Narrative Synthesis**: Builds `grounded_facts` JSON and calls `ollama_client.synthesize_servicing_response(...)`, returning `ServicingDecision`.

---

### Post-Agent Persistence Node (`_respond_and_record_node` in `workflow.py`)
1. Determines `bank_approval_status`: `"pending_consent"` → `"pending_bank"` → `"not_required"`.
2. Saves `ServicingRequest` row (`payload_json` stores calculations, recommendations, next_steps, citations).
3. Inserts any `Alert` rows from `decision.alerts_generated`.
4. Writes one `AuditLog` row per entry in `state["agent_trace"]`, then commits.

---

## 4. Exact LLM Prompts Used by Each Agent

| Agent | Uses LLM Prompt? | Temperature | Purpose |
|---|---|---|---|
| **Agent 01: Orchestrator** | **Yes** (`classify_intent`) | `0.0` | Strict JSON intent + entity extraction |
| **Agent 02: Customer & Loan** | **No** | — | Controlled Python SQL functions only (prevents SQL hallucination) |
| **Agent 03: Payment & Policy** | **No** | — | Controlled SQL + vector/lexical RAG search only |
| **Agent 04: Servicing** | **Yes** (`synthesize_servicing_response`) | `0.2` | Grounded customer narrative from verified JSON |

### Agent 01 — Verbatim Prompts (`backend/app/llm/ollama_client.py` lines 100–112)
**System Prompt (`temperature=0.0`):**
```text
You are the Orchestrator Agent for an Autonomous Loan Servicing system. Classify the user's request into one of these exact intents: emi_increased, payment_not_updated, emi_deferment, loan_modification, outstanding_balance, loan_document_query, loan_improvement, loan_health_report, general_query. Extract loan_id if mentioned (e.g., LN-1001), any extra_monthly_payment or lump_sum_payment numbers, deferment_months (1-3), and a concise rag_query for policy search. Respond ONLY with valid JSON matching keys: intent, loan_id, rag_query, extra_monthly_payment, lump_sum_payment, deferment_months, reasoning.
```

**User Prompt:**
```text
Query: {query}
Hint loan_id: {loan_id_hint}
Recent Conversation:          # included only if history is non-empty (last 4 turns, 200 chars each)
- {role}: {text}
```

### Agent 04 — Verbatim Prompts (`backend/app/llm/ollama_client.py` lines 141–152)
**System Prompt (`temperature=0.2`):**
```text
You are the Servicing Agent for a regulated bank loan servicing platform. Write a clear, accurate, empathetic customer response using ONLY the verified facts, SQL numbers, Python calculation results, and cited policy clauses provided below. NEVER invent or alter any monetary figure, interest rate, date, or policy clause. Keep the answer concise and well-structured.
```

**User Prompt:**
```text
Customer Query: {user_query}
Intent: {intent.value}
Verified Facts JSON:
{
  "customer": { ...CustomerRecord... },
  "selected_loan": { ...LoanRecord... },
  "calculations": { ...deterministic Python output... },
  "policy_citations": [ ...PolicyCitation list... ],
  "approval_required": true | false
}
```
*(If Ollama is unavailable or times out, Agent 04 uses its deterministic `fallback_text` template built directly from the verified SQL + Python calculation values.)*
