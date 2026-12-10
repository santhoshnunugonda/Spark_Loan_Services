import React from "react";

export function StatusBadge({ value }) {
  const v = String(value || "").toLowerCase();
  let cls = "badge-info";
  if (["confirmed", "paid", "verified", "approved", "active", "healthy", "not_required", "resolved"].includes(v)) {
    cls = "badge-ok";
  } else if (["pending", "pending_settlement", "pending_consent", "pending_bank", "pending_renewal", "warning", "watchlist", "deferred"].includes(v)) {
    cls = "badge-warn";
  } else if (["failed", "reversed", "overdue", "rejected", "critical", "delinquent", "at risk"].includes(v)) {
    cls = "badge-danger";
  }
  return <span className={`badge ${cls}`}>{String(value).replaceAll("_", " ")}</span>;
}
