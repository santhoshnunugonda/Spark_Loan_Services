import React from "react";
import { IconDownload } from "./Icons";
import { HealthGauge } from "./PayoffChart";
import { StatusBadge } from "./StatusBadge";

export function ReportsDocsView({
  user,
  activeLoan,
  workspace,
  documents,
  auditLogs,
  busyAction,
  onDownloadPdf,
  onRenewKyc,
  onUploadDoc,
}) {
  if (!activeLoan || !workspace) return null;

  return (
    <div className="grid-2">
      <div className="card">
        <h3>Loan Health &amp; KYC Status — <span className="mono">{activeLoan.loan_id}</span></h3>
        <HealthGauge score={workspace.health?.health_score} rating={workspace.health?.health_rating} />
        <div className="metric-pair" style={{ marginTop: 16 }}>
          <div className="mini-box">
            <span>EMI-to-Income Ratio</span>
            <strong className="mono">{workspace.health?.emi_to_income_pct}%</strong>
          </div>
          <div className="mini-box">
            <span>KYC Status</span>
            <strong style={{ fontSize: 15 }}><StatusBadge value={workspace.health?.kyc_status} /></strong>
          </div>
        </div>
        <ul style={{ paddingLeft: 18 }}>
          {workspace.health?.observations?.map((obs, i) => <li key={i} style={{ marginBottom: 4 }}>{obs}</li>)}
        </ul>
        <div style={{ display: "flex", gap: 10, marginTop: 14, flexWrap: "wrap" }}>
          <button className="btn btn-primary" disabled={busyAction} onClick={() => onDownloadPdf(activeLoan.loan_id)}>
            <IconDownload /> Download ReportLab PDF
          </button>
          {user.kyc_status !== "verified" && (
            <button className="btn btn-navy" disabled={busyAction} onClick={onRenewKyc}>
              Complete KYC Renewal
            </button>
          )}
        </div>
      </div>

      <div className="card">
        <h3>Policy RAG Knowledge Base</h3>
        <p className="muted">
          Indexed documents queried by Agent 03.{user.role === "bank_officer" ? " Bank Officers can upload .txt, .md, .pdf, or .docx files (max 10 MiB)." : ""}
        </p>
        {user.role === "bank_officer" && (
          <div style={{ margin: "12px 0" }}>
            <input aria-label="Upload policy document" type="file" accept=".txt,.md,.pdf,.docx" disabled={busyAction} onChange={onUploadDoc} />
          </div>
        )}
        <table>
          <thead>
            <tr><th>Document</th><th>Format</th><th>Size</th></tr>
          </thead>
          <tbody>
            {documents.map((d) => (
              <tr key={d.name}>
                <td>{d.name}</td>
                <td><span className="badge badge-info">{d.type}</span></td>
                <td className="mono">{(d.size_bytes / 1024).toFixed(1)} KB</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card" style={{ gridColumn: "1 / -1" }}>
        <h3>Immutable Agent &amp; Ledger Audit Trail</h3>
        <table>
          <thead>
            <tr><th>Timestamp</th><th>Agent / Gate</th><th>Action</th><th>Loan</th></tr>
          </thead>
          <tbody>
            {auditLogs.slice(0, 15).map((log) => (
              <tr key={log.audit_id}>
                <td className="muted mono">{log.created_at.slice(0, 19).replace("T", " ")}</td>
                <td><strong>{log.agent_name}</strong></td>
                <td>{log.action}</td>
                <td className="mono">{log.loan_id || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
