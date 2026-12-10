import React from "react";
import { StatusBadge } from "./StatusBadge";

export function AlertsView({ user, alerts, busyAction, onRunMonitoring, onResolveAlert }) {
  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <h3 style={{ margin: 0 }}>Proactive Alerts &amp; Periodic Monitoring</h3>
        {user.role === "bank_officer" && (
          <button className="btn btn-navy" disabled={busyAction} onClick={onRunMonitoring}>
            Run APScheduler Scan Now
          </button>
        )}
      </div>
      <table>
        <thead>
          <tr><th>Loan</th><th>Alert</th><th>Severity</th><th>Action</th><th>Status</th></tr>
        </thead>
        <tbody>
          {alerts.map((a) => (
            <tr key={a.alert_id}>
              <td className="mono"><strong>{a.loan_id || "-"}</strong></td>
              <td>
                <strong>{a.title}</strong>
                <div className="muted">{a.message}</div>
              </td>
              <td><StatusBadge value={a.severity} /></td>
              <td>{a.action_required}</td>
              <td>
                {a.is_resolved ? (
                  <StatusBadge value="resolved" />
                ) : (
                  <button className="btn btn-outline btn-sm" disabled={busyAction} onClick={() => onResolveAlert(a.alert_id)}>
                    Resolve
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
