import React from "react";
import { IconDownload, IconSend, IconSparkles } from "./Icons";
import { HealthGauge } from "./PayoffChart";
import { StatusBadge } from "./StatusBadge";

const STARTER_CARDS = [
  { title: "EMI Spike Diagnosis", desc: "Compare rate reset, schedule & Clause 4.2 evidence", text: "Why has my EMI increased on LN-1001?" },
  { title: "ACH Payment Reconciliation", desc: "Inspect unconfirmed or delayed transactions", text: "My recent ACH payment is not updated on LN-1001" },
  { title: "Hardship EMI Deferment", desc: "Check Clause 7.1 eligibility & dual authorization", text: "I want to request a 2-month EMI deferment on LN-1001" },
  { title: "Prepayment Savings Plan", desc: "Calculate months & interest saved with extra payments", text: "How can I improve my loan with ₹500 extra monthly payment?" },
];

const QUICK_CHIPS = [
  { label: "Modify tenure", text: "Can I modify my loan tenure to lower my EMI?" },
  { label: "Outstanding balance", text: "What is my current outstanding balance?" },
  { label: "Prepayment policy", text: "What does the policy say about prepayment penalties?" },
  { label: "Loan health report", text: "Generate a loan health report" },
];

function CalculationVisual({ turn, userRole, busyAction, onReconcile }) {
  const c = turn?.calculations || {};
  const intent = turn?.intent;

  if (intent === "emi_increased" && c.current_emi !== undefined) {
    return (
      <div className="metric-pair" style={{ marginBottom: 14 }}>
        <div className="mini-box">
          <span>Previous EMI</span>
          <strong className="mono">₹{Number(c.previous_emi).toLocaleString("en-IN")}</strong>
        </div>
        <div className="mini-box" style={{ borderColor: "#f59e0b" }}>
          <span>Current EMI (+₹{c.emi_delta})</span>
          <strong className="mono">₹{Number(c.current_emi).toLocaleString("en-IN")}</strong>
        </div>
        <div className="mini-box">
          <span>Interest Reset</span>
          <strong className="mono">{c.previous_interest_rate}% → {c.current_interest_rate}%</strong>
        </div>
        <div className="mini-box">
          <span>EMI Delta</span>
          <strong className="mono">+{c.emi_pct_change}%</strong>
        </div>
      </div>
    );
  }

  if (intent === "payment_not_updated") {
    const unconfirmed = c.unconfirmed_payments || [];
    return (
      <div style={{ marginBottom: 14 }}>
        {unconfirmed.length > 0 ? (
          unconfirmed.map((p) => (
            <div key={p.payment_id} className="mini-box" style={{ borderColor: "#f59e0b", marginBottom: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div>
                  <span>Unconfirmed {p.payment_mode} Transaction</span>
                  <strong className="mono">{p.transaction_ref} • ₹{Number(p.amount).toLocaleString("en-IN")}</strong>
                  <div className="muted">{p.remarks}</div>
                </div>
                {userRole === "bank_officer" && (
                  <button className="btn btn-primary btn-sm" disabled={busyAction} onClick={() => onReconcile(p.payment_id)}>
                    Reconcile
                  </button>
                )}
              </div>
            </div>
          ))
        ) : (
          <div className="mini-box">
            <span>Reconciliation Status</span>
            <strong>All Recent Payments Confirmed</strong>
          </div>
        )}
      </div>
    );
  }

  if (intent === "loan_improvement" && c.extra_monthly_scenario) {
    const ex = c.extra_monthly_scenario;
    const lp = c.lump_sum_scenario;
    return (
      <div className="metric-pair" style={{ marginBottom: 14 }}>
        <div className="mini-box" style={{ borderColor: "var(--teal)" }}>
          <span>+₹{ex.extra_monthly_amount}/mo Extra</span>
          <strong className="mono">Save ₹{Number(ex.interest_saved).toLocaleString("en-IN")}</strong>
          <div className="muted">{ex.months_saved} months faster</div>
        </div>
        <div className="mini-box">
          <span>₹{Number(lp.lump_sum_amount).toLocaleString("en-IN")} Lump Sum</span>
          <strong className="mono">Save ₹{Number(lp.interest_saved).toLocaleString("en-IN")}</strong>
          <div className="muted">{lp.months_saved} months faster</div>
        </div>
      </div>
    );
  }

  if (intent === "loan_modification" && c.proposed_new_emi !== undefined) {
    return (
      <div className="metric-pair" style={{ marginBottom: 14 }}>
        <div className="mini-box">
          <span>Current EMI</span>
          <strong className="mono">₹{Number(c.current_emi).toLocaleString("en-IN")}</strong>
        </div>
        <div className="mini-box" style={{ borderColor: "var(--teal)" }}>
          <span>Proposed EMI (+{c.proposed_extension_months} mo)</span>
          <strong className="mono">₹{Number(c.proposed_new_emi).toLocaleString("en-IN")}</strong>
          <div className="muted">Relief: ₹{c.estimated_monthly_emi_relief}/mo</div>
        </div>
      </div>
    );
  }

  if (intent === "emi_deferment" && c.requested_deferment_months !== undefined) {
    return (
      <div style={{ marginBottom: 14 }}>
        <div className="metric-pair">
          <div className="mini-box">
            <span>Requested Pause</span>
            <strong>{c.requested_deferment_months} Month(s)</strong>
          </div>
          <div className="mini-box">
            <span>Clause 7.1 Check</span>
            <strong>{c.eligible ? "Eligible" : "Escalation Needed"}</strong>
          </div>
        </div>
        {(c.eligibility_reasons || []).map((r, idx) => (
          <div key={idx} className="muted" style={{ marginBottom: 4 }}>• {r}</div>
        ))}
      </div>
    );
  }

  if (intent === "outstanding_balance" && c.selected_loan) {
    return (
      <div className="metric-pair" style={{ marginBottom: 14 }}>
        <div className="mini-box" style={{ borderColor: "var(--teal)" }}>
          <span>{c.selected_loan.loan_id} Balance</span>
          <strong className="mono">₹{Number(c.selected_loan.outstanding_balance).toLocaleString("en-IN")}</strong>
        </div>
        <div className="mini-box">
          <span>All Loans Total</span>
          <strong className="mono">₹{Number(c.all_loans_total_outstanding).toLocaleString("en-IN")}</strong>
        </div>
      </div>
    );
  }

  if (intent === "loan_health_report" && c.health_score !== undefined) {
    return (
      <div style={{ marginBottom: 14 }}>
        <HealthGauge score={c.health_score} rating={c.health_rating} />
      </div>
    );
  }

  return null;
}

export function ChatView({
  user,
  chatHistory,
  latestTurn,
  query,
  setQuery,
  sending,
  busyAction,
  chatEndRef,
  onSendChat,
  onClearChat,
  onGiveConsent,
  onDownloadPdf,
  onReconcile,
}) {
  const activeAgents = new Set((latestTurn?.agent_trace || []).map((t) => t.agent));
  const sqlFunctionsUsed = (latestTurn?.agent_trace || []).flatMap((t) => t.details?.sql_functions_called || []);

  return (
    <div className="grid-chat">
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <h3 style={{ margin: 0, display: "flex", alignItems: "center", gap: 8 }}>
            <IconSparkles /> Servicing Conversation
          </h3>
          {chatHistory.length > 0 && (
            <button className="btn btn-outline btn-sm" onClick={onClearChat}>
              Clear Chat
            </button>
          )}
        </div>

        <div className="demo-pills">
          {QUICK_CHIPS.map((p) => (
            <button key={p.label} className="pill-btn" onClick={() => onSendChat(p.text)} disabled={sending}>
              {p.label}
            </button>
          ))}
        </div>

        <div className="chat-log">
          {chatHistory.length === 0 && (
            <div>
              <div className="starter-grid">
                {STARTER_CARDS.map((card) => (
                  <button
                    key={card.title}
                    className="starter-card"
                    onClick={() => onSendChat(card.text)}
                    disabled={sending}
                  >
                    <strong>{card.title}</strong>
                    <span>{card.desc}</span>
                  </button>
                ))}
              </div>
              <p className="muted" style={{ textAlign: "center", marginTop: 8 }}>
                Multi-turn enabled — try follow-ups like <em>"What if I pay ₹350 extra?"</em>
              </p>
            </div>
          )}

          {chatHistory.map((item, idx) =>
            item.role === "user" ? (
              <div key={idx} className="msg msg-user">{item.text}</div>
            ) : (
              <div key={idx} className="msg msg-agent">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <span className="badge badge-info">{item.data.intent.replaceAll("_", " ")}</span>
                  <StatusBadge value={item.data.bank_approval_status} />
                </div>
                <p style={{ margin: "0 0 8px" }}>{item.data.customer_response}</p>
                {item.data.recommendations?.length > 0 && (
                  <ul style={{ margin: "6px 0", paddingLeft: 18 }}>
                    {item.data.recommendations.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                )}
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                  {item.data.requires_customer_consent &&
                    item.data.bank_approval_status === "pending_consent" &&
                    user.role !== "bank_officer" && (
                      <button className="btn btn-primary btn-sm" disabled={busyAction} onClick={() => onGiveConsent(item.data.request_id)}>
                        Give Customer Consent &amp; Submit
                      </button>
                    )}
                  {item.data.loan_id && (
                    <button className="btn btn-outline btn-sm" disabled={busyAction} onClick={() => onDownloadPdf(item.data.loan_id)}>
                      <IconDownload size={13} /> PDF Summary
                    </button>
                  )}
                </div>
              </div>
            )
          )}

          {sending && (
            <div className="msg msg-agent" style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <div className="typing-dots"><span /><span /><span /></div>
              <span className="muted">Orchestrating LangGraph agents &amp; querying SQL/RAG...</span>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSendChat();
          }}
          style={{ display: "flex", gap: 10 }}
        >
          <input
            aria-label="Ask a loan servicing question"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask about EMI changes, pending payments, deferment, prepayment savings..."
          />
          <button className="btn btn-primary" type="submit" disabled={sending}>
            <IconSend /> {sending ? "Routing" : "Send"}
          </button>
        </form>
      </section>

      <aside className="card">
        <h3>LangGraph Execution &amp; Evidence</h3>
        <div className="pipeline-box">
          <div className={`pipe-node ${activeAgents.has("01_orchestrator_agent") ? "active" : ""}`}>01 Orchestrator</div>
          <div className={`pipe-node ${activeAgents.has("02_customer_loan_agent") ? "active" : ""}`}>02 Customer/Loan</div>
          <div className={`pipe-node ${activeAgents.has("03_payment_policy_agent") ? "active" : ""}`}>03 Payment/RAG</div>
          <div className={`pipe-node ${activeAgents.has("04_servicing_agent") ? "active" : ""}`}>04 Servicing</div>
        </div>

        {!latestTurn ? (
          <p className="muted">Send a query to inspect parallel LangGraph branches, whitelisted SQL calls, verified calculations, and policy RAG citations.</p>
        ) : (
          <>
            <CalculationVisual turn={latestTurn} userRole={user.role} busyAction={busyAction} onReconcile={onReconcile} />

            {sqlFunctionsUsed.length > 0 && (
              <div style={{ marginBottom: 14 }}>
                <div className="kpi-label" style={{ marginBottom: 6 }}>Controlled SQL Queries Executed</div>
                <div className="demo-pills">
                  {sqlFunctionsUsed.map((fn, idx) => (
                    <span key={idx} className="badge badge-info mono" style={{ textTransform: "none", fontSize: 11 }}>
                      {fn}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <h4 style={{ margin: "10px 0 8px", fontSize: 13, color: "var(--navy)" }}>Policy Evidence Citations (RAG)</h4>
            {latestTurn.evidence_citations?.length ? (
              latestTurn.evidence_citations.map((c, i) => (
                <div key={i} className="citation-card">
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, gap: 8 }}>
                    <span>{c.doc_name}</span>
                    <span className="muted">Page {c.page} • {c.clause}</span>
                  </div>
                  <div className="muted" style={{ marginTop: 4 }}>{c.snippet.slice(0, 185)}...</div>
                </div>
              ))
            ) : (
              <p className="muted">No policy RAG lookup needed for this intent.</p>
            )}

            <h4 style={{ margin: "12px 0 6px", fontSize: 13, color: "var(--navy)" }}>Bank Officer Summary</h4>
            <div className="mini-box" style={{ fontSize: 12.5 }}>{latestTurn.bank_summary}</div>
          </>
        )}
      </aside>
    </div>
  );
}
