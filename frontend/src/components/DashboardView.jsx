import React, { useState } from "react";
import { IconDownload, IconPlus } from "./Icons";
import { PayoffChart } from "./PayoffChart";
import { StatusBadge } from "./StatusBadge";

function previewEmi(principal, annualRate, months) {
  const p = Number(principal);
  const r = Number(annualRate) / 100 / 12;
  const n = Number(months);
  if (!p || p <= 0 || !n || n <= 0) return 0;
  if (!r) return Math.round((p / n) * 100) / 100;
  const f = (1 + r) ** n;
  return Math.round(((p * r * f) / (f - 1)) * 100) / 100;
}

export function DashboardView({
  user,
  customers,
  loans,
  activeLoan,
  workspace,
  ledger,
  simExtra,
  setSimExtra,
  simLump,
  setSimLump,
  simResult,
  payAmount,
  setPayAmount,
  payMode,
  setPayMode,
  busyAction,
  onSelectLoan,
  onRunSimulation,
  onInitiatePayment,
  onSandboxSettle,
  onReconcile,
  onDownloadCsv,
  onCreateLoan,
}) {
  const [showAddLoan, setShowAddLoan] = useState(false);
  const [newCustomerId, setNewCustomerId] = useState(customers?.[0]?.customer_id || "");
  const [newLoanType, setNewLoanType] = useState("Personal Loan");
  const [newPrincipal, setNewPrincipal] = useState("35000");
  const [newRate, setNewRate] = useState("9.25");
  const [newRateType, setNewRateType] = useState("floating");
  const [newTenure, setNewTenure] = useState("48");

  const estimatedEmi = previewEmi(newPrincipal, newRate, newTenure);

  const handleSubmitLoan = async (e) => {
    e.preventDefault();
    const ok = await onCreateLoan({
      customer_id: user.role === "bank_officer" ? (newCustomerId || customers?.[0]?.customer_id) : undefined,
      loan_type: newLoanType,
      principal_amount: Number(newPrincipal),
      interest_rate: Number(newRate),
      rate_type: newRateType,
      tenure_months: Number(newTenure),
    });
    if (ok) setShowAddLoan(false);
  };

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, gap: 10, flexWrap: "wrap" }}>
        <div className="muted">
          Showing <strong>{loans.length}</strong> active loan account(s)
        </div>
        <button className="btn btn-primary btn-sm" onClick={() => setShowAddLoan((v) => !v)}>
          <IconPlus /> {showAddLoan ? "Close Form" : "Add New Loan"}
        </button>
      </div>

      {showAddLoan && (
        <div className="card" style={{ marginBottom: 18, borderColor: "var(--teal)" }}>
          <h3>Originate New Loan Account</h3>
          <form onSubmit={handleSubmitLoan}>
            <div className="grid-2">
              {user.role === "bank_officer" && (
                <div className="field">
                  <label htmlFor="new-loan-customer">Customer</label>
                  <select
                    id="new-loan-customer"
                    value={newCustomerId || customers?.[0]?.customer_id || ""}
                    onChange={(e) => setNewCustomerId(e.target.value)}
                  >
                    {(customers || []).map((c) => (
                      <option key={c.customer_id} value={c.customer_id}>
                        {c.full_name} ({c.customer_id})
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <div className="field">
                <label htmlFor="new-loan-type">Loan Type</label>
                <select id="new-loan-type" value={newLoanType} onChange={(e) => setNewLoanType(e.target.value)}>
                  <option value="Home Loan">Home Loan</option>
                  <option value="Auto Loan">Auto Loan</option>
                  <option value="Personal Loan">Personal Loan</option>
                  <option value="Education Loan">Education Loan</option>
                  <option value="Business Loan">Business Loan</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="new-loan-principal">Principal Amount (₹)</label>
                <input id="new-loan-principal" type="number" min="500" step="100" value={newPrincipal} onChange={(e) => setNewPrincipal(e.target.value)} required />
              </div>
              <div className="field">
                <label htmlFor="new-loan-rate">Annual Interest Rate (%)</label>
                <input id="new-loan-rate" type="number" min="0.5" max="45" step="0.05" value={newRate} onChange={(e) => setNewRate(e.target.value)} required />
              </div>
              <div className="field">
                <label htmlFor="new-loan-rate-type">Rate Type</label>
                <select id="new-loan-rate-type" value={newRateType} onChange={(e) => setNewRateType(e.target.value)}>
                  <option value="floating">Floating (EBLR-linked)</option>
                  <option value="fixed">Fixed</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="new-loan-tenure">Tenure (Months)</label>
                <input id="new-loan-tenure" type="number" min="1" max="360" step="1" value={newTenure} onChange={(e) => setNewTenure(e.target.value)} required />
              </div>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 6, flexWrap: "wrap", gap: 12 }}>
              <div className="mini-box" style={{ padding: "8px 14px" }}>
                <span>Estimated Monthly EMI (Deterministic)</span>
                <strong className="mono">₹{estimatedEmi.toLocaleString("en-IN")} / mo</strong>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn btn-outline" onClick={() => setShowAddLoan(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={busyAction}>Create Loan Account</button>
              </div>
            </div>
          </form>
        </div>
      )}

      {!activeLoan || !workspace ? (
        <div className="card">
          <p className="muted">No loans found yet. Click <strong>Add New Loan</strong> above to originate one.</p>
        </div>
      ) : (
        <>
      {loans.length > 1 && (
        <div className="loan-switcher-grid">
          {loans.map((l) => {
            const repaidPct = Math.max(0, Math.min(100, Math.round(((l.principal_amount - l.outstanding_balance) / l.principal_amount) * 100)));
            return (
              <button
                key={l.loan_id}
                className={`loan-chip-card ${l.loan_id === activeLoan.loan_id ? "active" : ""}`}
                onClick={() => onSelectLoan(l.loan_id)}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong className="mono" style={{ color: "var(--navy)" }}>{l.loan_id} • {l.loan_type}</strong>
                  <StatusBadge value={l.status} />
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 8, fontSize: 13 }}>
                  <span className="muted">Balance: <strong className="mono">₹{l.outstanding_balance.toLocaleString("en-IN")}</strong></span>
                  <span className="muted">{repaidPct}% repaid</span>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${repaidPct}%` }} />
                </div>
              </button>
            );
          })}
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Loan Account</div>
          <div className="kpi-value mono">{activeLoan.loan_id}</div>
          <div className="muted">{activeLoan.loan_type} • <StatusBadge value={activeLoan.status} /></div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Outstanding Balance</div>
          <div className="kpi-value mono">₹{activeLoan.outstanding_balance.toLocaleString("en-IN")}</div>
          <div className="muted">Original: ₹{activeLoan.principal_amount.toLocaleString("en-IN")}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Current EMI</div>
          <div className="kpi-value mono">₹{activeLoan.current_emi.toLocaleString("en-IN")}</div>
          <div className="muted">Rate: {activeLoan.interest_rate}% ({activeLoan.rate_type})</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Next Due Date</div>
          <div className="kpi-value mono">{activeLoan.next_due_date}</div>
          <div className="muted">{activeLoan.remaining_tenure_months} installments left</div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 20 }}>
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10, flexWrap: "wrap", gap: 8 }}>
            <h3 style={{ margin: 0 }}>Prepayment &amp; Payoff Simulator</h3>
            <div className="demo-pills">
              <button className="pill-btn" onClick={() => { setSimExtra(250); setSimLump(0); onRunSimulation(activeLoan.loan_id, 250, 0); }}>+₹250/mo</button>
              <button className="pill-btn" onClick={() => { setSimExtra(500); setSimLump(5000); onRunSimulation(activeLoan.loan_id, 500, 5000); }}>+₹500 + ₹5k</button>
              <button className="pill-btn" onClick={() => { setSimExtra(0); setSimLump(10000); onRunSimulation(activeLoan.loan_id, 0, 10000); }}>₹10k Lump</button>
            </div>
          </div>
          <div className="field">
            <label htmlFor="sim-extra">Extra Monthly Payment: <strong className="mono">₹{simExtra.toLocaleString("en-IN")}/mo</strong></label>
            <input
              id="sim-extra"
              type="range"
              min="0"
              max="2000"
              step="50"
              value={simExtra}
              onChange={(e) => {
                const v = Number(e.target.value);
                setSimExtra(v);
                onRunSimulation(activeLoan.loan_id, v, simLump);
              }}
            />
          </div>
          <div className="field">
            <label htmlFor="sim-lump">One-Time Lump Sum Prepayment: <strong className="mono">₹{simLump.toLocaleString("en-IN")}</strong></label>
            <input
              id="sim-lump"
              type="range"
              min="0"
              max={Math.min(50000, Math.round(activeLoan.outstanding_balance))}
              step="500"
              value={simLump}
              onChange={(e) => {
                const v = Number(e.target.value);
                setSimLump(v);
                onRunSimulation(activeLoan.loan_id, simExtra, v);
              }}
            />
          </div>
          {simResult && (
            <div className="metric-pair">
              <div className="mini-box" style={{ borderColor: "var(--teal)" }}>
                <span>Total Interest Saved</span>
                <strong className="mono">₹{simResult.interest_saved.toLocaleString("en-IN")}</strong>
              </div>
              <div className="mini-box">
                <span>Months Shaved Off</span>
                <strong className="mono">{simResult.months_saved} months</strong>
              </div>
            </div>
          )}
          <PayoffChart curve={simResult?.curve || []} />
        </div>

        <div className="card">
          <h3>Initiate Payment Intent (Idempotent)</h3>
          <p className="muted">
            Creates a <span className="mono">pending_settlement</span> payment on <span className="mono">{activeLoan.loan_id}</span>. Ledger balance updates only after verified settlement callback (Interest → Principal waterfall).
          </p>
          <form onSubmit={onInitiatePayment} style={{ marginTop: 14 }}>
            <div className="field">
              <label htmlFor="pay-amt">Amount (₹)</label>
              <input id="pay-amt" type="number" step="0.01" min="1" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="pay-mode">Payment Mode</label>
              <select id="pay-mode" value={payMode} onChange={(e) => setPayMode(e.target.value)}>
                <option value="UPI">Instant UPI</option>
                <option value="AutoDebit">AutoDebit</option>
                <option value="Wire">Bank Wire</option>
                <option value="ACH">ACH Transfer</option>
              </select>
            </div>
            <button className="btn btn-primary" type="submit" disabled={busyAction}>Initiate Payment Intent</button>
          </form>

          <div style={{ marginTop: 22, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <h4 style={{ margin: 0, color: "var(--navy)" }}>Upcoming EMI Schedule</h4>
              <button className="btn btn-outline btn-sm" disabled={busyAction} onClick={() => onDownloadCsv(activeLoan.loan_id)}>
                <IconDownload size={13} /> Full Schedule CSV
              </button>
            </div>
            <table>
              <thead>
                <tr><th>#</th><th>Due Date</th><th>EMI</th><th>Status</th></tr>
              </thead>
              <tbody>
                {workspace.schedule.map((s) => (
                  <tr key={s.schedule_id}>
                    <td className="mono">{s.installment_number}</td>
                    <td className="mono">{s.due_date}</td>
                    <td className="mono">₹{s.scheduled_emi.toLocaleString("en-IN")}</td>
                    <td><StatusBadge value={s.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>Payment &amp; Settlement History</h3>
          <table>
            <thead>
              <tr>
                <th>Reference</th>
                <th>Mode</th>
                <th>Amount</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {workspace.payments.map((p) => (
                <tr key={p.payment_id}>
                  <td>
                    <strong className="mono">{p.transaction_ref}</strong>
                    <div className="muted" style={{ fontSize: 11.5 }}>{p.remarks}</div>
                  </td>
                  <td>{p.payment_mode}</td>
                  <td className="mono">₹{p.amount.toLocaleString("en-IN")}</td>
                  <td><StatusBadge value={p.status} /></td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {p.status === "pending_settlement" && (
                        <button className="btn btn-primary btn-sm" disabled={busyAction} onClick={() => onSandboxSettle(p)}>
                          Settle (Sandbox)
                        </button>
                      )}
                      {p.status !== "confirmed" && user.role === "bank_officer" && (
                        <button className="btn btn-navy btn-sm" disabled={busyAction} onClick={() => onReconcile(p.payment_id)}>
                          Officer Reconcile
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Itemized Loan Ledger (Decimal Allocation)</h3>
          <table>
            <thead>
              <tr>
                <th>Type</th>
                <th>Total</th>
                <th>Interest</th>
                <th>Principal</th>
                <th>Balance After</th>
              </tr>
            </thead>
            <tbody>
              {ledger.length === 0 ? (
                <tr><td colSpan="5" className="muted">No ledger postings yet for this account.</td></tr>
              ) : (
                ledger.map((e) => (
                  <tr key={e.entry_id}>
                    <td><span className="badge badge-info">{e.entry_type.replaceAll("_", " ")}</span></td>
                    <td className="mono">₹{e.total_amount.toLocaleString("en-IN")}</td>
                    <td className="mono">₹{e.interest_applied.toLocaleString("en-IN")}</td>
                    <td className="mono">₹{e.principal_applied.toLocaleString("en-IN")}</td>
                    <td className="mono"><strong>₹{e.balance_after.toLocaleString("en-IN")}</strong></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
        </>
      )}
    </div>
  );
}
