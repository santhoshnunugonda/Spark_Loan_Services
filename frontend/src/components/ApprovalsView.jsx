import React from "react";
import { StatusBadge } from "./StatusBadge";

export function ApprovalsView({ user, requests, busyAction, onGiveConsent, onBankDecision }) {
  return (
    <div className="card">
      <h3>Clause 7.3 Dual-Authorization Queue</h3>
      <p className="muted" style={{ marginBottom: 14 }}>
        Customer-impacting changes (deferment / modification) require Step 1: Owning Customer Consent, then Step 2: Bank Officer Authorization.
      </p>
      <table>
        <thead>
          <tr><th>Loan</th><th>Request</th><th>Authorization Flow</th><th>Status</th><th>Actions</th></tr>
        </thead>
        <tbody>
          {requests.map((r) => (
            <tr key={r.request_id}>
              <td className="mono"><strong>{r.loan_id || "-"}</strong></td>
              <td>
                <strong>{r.intent.replaceAll("_", " ")}</strong>
                <div className="muted">{r.bank_summary}</div>
              </td>
              <td>
                <div className="step-pills">
                  <span className="step-chip done">1. Requested</span>
                  <span className={`step-chip ${r.customer_consented || !r.requires_customer_consent ? "done" : ""}`}>
                    2. Consent
                  </span>
                  <span className={`step-chip ${r.bank_approval_status === "approved" ? "done" : ""}`}>
                    3. Bank Auth
                  </span>
                </div>
              </td>
              <td><StatusBadge value={r.bank_approval_status} /></td>
              <td style={{ display: "flex", gap: 6 }}>
                {r.requires_customer_consent &&
                  !r.customer_consented &&
                  r.bank_approval_status === "pending_consent" &&
                  user.customer_id === r.customer_id && (
                    <button className="btn btn-primary btn-sm" disabled={busyAction} onClick={() => onGiveConsent(r.request_id)}>
                      Give Consent
                    </button>
                  )}
                {user.role === "bank_officer" && r.bank_approval_status === "pending_bank" && (
                  <>
                    <button className="btn btn-primary btn-sm" disabled={busyAction} onClick={() => onBankDecision(r.request_id, true)}>
                      Approve
                    </button>
                    <button className="btn btn-danger btn-sm" disabled={busyAction} onClick={() => onBankDecision(r.request_id, false)}>
                      Reject
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
