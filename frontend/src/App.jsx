import React, { useEffect, useRef, useState } from "react";
import api from "./api";
import { AlertsView } from "./components/AlertsView";
import { ApprovalsView } from "./components/ApprovalsView";
import { ChatView } from "./components/ChatView";
import { DashboardView } from "./components/DashboardView";
import {
  IconBell,
  IconChat,
  IconDashboard,
  IconDownload,
  IconFileText,
  IconShieldCheck,
  IconSunMoon,
} from "./components/Icons";
import { HomeView } from "./components/HomeView";
import { LoginView } from "./components/LoginView";
import { ReportsDocsView } from "./components/ReportsDocsView";
import { StatusBadge } from "./components/StatusBadge";

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem("sparx_theme") || "light");
  const [user, setUser] = useState(null);
  const [publicPage, setPublicPage] = useState("home"); // "home" | "signin" | "signup"
  const [sysHealth, setSysHealth] = useState(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [loginError, setLoginError] = useState("");

  const [tab, setTab] = useState("chat");
  const [customers, setCustomers] = useState([]);
  const [loans, setLoans] = useState([]);
  const [selectedLoanId, setSelectedLoanId] = useState("");
  const [workspace, setWorkspace] = useState(null);
  const [ledger, setLedger] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [requests, setRequests] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [documents, setDocuments] = useState([]);

  const [query, setQuery] = useState("");
  const [chatHistory, setChatHistory] = useState([]);
  const [latestTurn, setLatestTurn] = useState(null);
  const [sending, setSending] = useState(false);
  const [banner, setBanner] = useState("");
  const [errorBanner, setErrorBanner] = useState("");
  const [busyAction, setBusyAction] = useState(false);

  const [simExtra, setSimExtra] = useState(400);
  const [simLump, setSimLump] = useState(5000);
  const [simResult, setSimResult] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [payMode, setPayMode] = useState("UPI");

  const chatEndRef = useRef(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("sparx_theme", theme);
  }, [theme]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatHistory, sending]);

  useEffect(() => {
    api.get("/health").then((r) => setSysHealth(r.data)).catch(() => {});
    const token = localStorage.getItem("sparx_token");
    if (token) {
      api
        .get("/api/auth/me")
        .then((res) => setUser(res.data))
        .catch(() => localStorage.removeItem("sparx_token"));
    }
  }, []);

  const formatApiError = (err, fallbackMsg) => {
    const detail = err?.response?.data?.detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => d?.msg || JSON.stringify(d)).join("; ") || fallbackMsg;
    }
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    return fallbackMsg;
  };

  const runAction = async (fn, fallbackMsg) => {
    setErrorBanner("");
    setBusyAction(true);
    try {
      await fn();
    } catch (err) {
      setErrorBanner(formatApiError(err, fallbackMsg || "Action failed"));
    } finally {
      setBusyAction(false);
    }
  };

  const runSimulation = async (loanId, extraVal, lumpVal) => {
    if (!loanId) return;
    try {
      const res = await api.post(`/api/loans/${loanId}/simulate`, {
        extra_monthly_payment: Number(extraVal),
        lump_sum_payment: Number(lumpVal),
      });
      setSimResult(res.data);
    } catch (err) {
      setErrorBanner(formatApiError(err, "Simulation failed"));
    }
  };

  const loadLoanWorkspace = async (loanId) => {
    const [wsRes, ledgerRes] = await Promise.all([
      api.get(`/api/loans/${loanId}`),
      api.get(`/api/loans/${loanId}/ledger`),
    ]);
    setWorkspace(wsRes.data);
    setLedger(ledgerRes.data);
    setPayAmount(String(wsRes.data.loan.current_emi));
    runSimulation(loanId, simExtra, simLump);
  };

  const refreshData = async (preferredLoanId) => {
    try {
      const [meRes, loansRes, alertsRes, reqRes, auditRes, docsRes] = await Promise.all([
        api.get("/api/auth/me"),
        api.get("/api/loans"),
        api.get("/api/alerts"),
        api.get("/api/requests"),
        api.get("/api/audit-logs"),
        api.get("/api/documents"),
      ]);
      setUser(meRes.data);
      setLoans(loansRes.data);
      setAlerts(alertsRes.data);
      setRequests(reqRes.data);
      setAuditLogs(auditRes.data);
      setDocuments(docsRes.data.documents || []);

      if (meRes.data.role === "bank_officer") {
        api.get("/api/customers").then((cRes) => setCustomers(cRes.data)).catch(() => {});
      }

      const targetId =
        preferredLoanId ||
        selectedLoanId ||
        (loansRes.data.length > 0 ? loansRes.data[0].loan_id : "");
      if (targetId) {
        setSelectedLoanId(targetId);
        await loadLoanWorkspace(targetId);
      }
    } catch (err) {
      setErrorBanner(formatApiError(err, "Failed to refresh workspace data"));
    }
  };

  useEffect(() => {
    if (user?.customer_id && loans.length === 0) {
      refreshData();
    }
  }, [user?.customer_id]);

  const handleSelectLoan = async (loanId) => {
    setSelectedLoanId(loanId);
    await runAction(() => loadLoanWorkspace(loanId), "Unable to load selected loan workspace");
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError("");
    try {
      const res = await api.post("/api/auth/login", { email, password });
      localStorage.setItem("sparx_token", res.data.access_token);
      const meRes = await api.get("/api/auth/me");
      setUser(meRes.data);
    } catch (err) {
      setLoginError(formatApiError(err, "Login failed"));
    }
  };

  const handleSignup = async (e) => {
    e.preventDefault();
    setLoginError("");
    try {
      const res = await api.post("/api/auth/signup", {
        full_name: fullName,
        email,
        password,
      });
      localStorage.setItem("sparx_token", res.data.access_token);
      const meRes = await api.get("/api/auth/me");
      setUser(meRes.data);
      setTab("dashboard");
    } catch (err) {
      setLoginError(formatApiError(err, "Sign up failed"));
    }
  };

  const handleLogout = () => {
    localStorage.removeItem("sparx_token");
    setUser(null);
    setPublicPage("home");
    setEmail("");
    setPassword("");
    setFullName("");
    setLoginError("");
    setSelectedLoanId("");
    setCustomers([]);
    setAlerts([]);
    setRequests([]);
    setAuditLogs([]);
    setChatHistory([]);
    setLatestTurn(null);
    setLoans([]);
    setWorkspace(null);
    setLedger([]);
    setSimResult(null);
  };

  const sendChat = async (textOverride) => {
    const text = (textOverride ?? query).trim();
    if (!text || sending) return;
    if (text.length < 2) {
      setErrorBanner("Please enter at least 2 characters in Servicing Conversation.");
      return;
    }
    setSending(true);
    setBanner("");
    setErrorBanner("");

    const historyPayload = chatHistory.slice(-6).map((item) => ({
      role: item.role,
      text: item.role === "user" ? item.text : item.data.customer_response,
      intent: item.role === "agent" ? item.data.intent : undefined,
    }));

    setChatHistory((prev) => [...prev, { role: "user", text }]);
    if (!textOverride) setQuery("");

    try {
      const res = await api.post("/api/chat", {
        query: text,
        loan_id: selectedLoanId || undefined,
        history: historyPayload,
      });
      setLatestTurn(res.data);
      setChatHistory((prev) => [...prev, { role: "agent", data: res.data }]);
      try {
        await refreshData(res.data.loan_id || selectedLoanId);
      } catch {
        // Keep chat response visible even if background workspace refresh fails
      }
    } catch (err) {
      setErrorBanner(formatApiError(err, "Failed to contact servicing agents"));
    } finally {
      setSending(false);
    }
  };

  const giveConsent = (requestId) =>
    runAction(async () => {
      await api.post(`/api/requests/${requestId}/consent`, { consented: true });
      setBanner("Customer consent recorded! Request routed to Bank Officer approval queue.");
      await refreshData();
    }, "Unable to record customer consent");

  const bankDecision = (requestId, approved) =>
    runAction(async () => {
      await api.post(`/api/requests/${requestId}/bank-decision`, {
        approved,
        remarks: approved ? "Verified and approved in Bank Servicing Portal" : "Declined by officer",
      });
      setBanner(approved ? "Approved and applied to loan account." : "Request declined.");
      await refreshData();
    }, "Unable to record bank officer decision");

  const initiatePayment = (e) => {
    e.preventDefault();
    if (!selectedLoanId) return;
    const idemKey = window.crypto?.randomUUID ? window.crypto.randomUUID() : `idem-${Date.now()}`;
    runAction(async () => {
      const res = await api.post(
        `/api/loans/${selectedLoanId}/pay`,
        { amount: Number(payAmount), payment_mode: payMode },
        { headers: { "Idempotency-Key": idemKey } }
      );
      setBanner(`Payment intent ${res.data.transaction_ref} (₹${res.data.amount}) created as pending_settlement. Click 'Settle (Sandbox)' to allocate to ledger.`);
      await refreshData();
    }, "Unable to initiate payment intent");
  };

  const sandboxSettle = (payment) =>
    runAction(async () => {
      const res = await api.post(
        `/api/payments/${payment.payment_id}/settle`,
        { provider_ref: payment.provider_ref, settled: true },
        { headers: { "X-Sandbox-Settle": "true" } }
      );
      setBanner(
        `Settled ${payment.transaction_ref}: Interest ₹${res.data.interest_applied}, Principal ₹${res.data.principal_applied}. New balance: ₹${res.data.new_outstanding_balance.toLocaleString("en-IN")}`
      );
      await refreshData();
    }, "Settlement failed");

  const reconcilePayment = (paymentId) =>
    runAction(async () => {
      const res = await api.post(`/api/payments/${paymentId}/reconcile`);
      setBanner(
        `Payment ${paymentId} reconciled & posted to ledger (${res.data.alerts_resolved} alert resolved). New balance: ₹${res.data.new_outstanding_balance.toLocaleString("en-IN")}`
      );
      await refreshData();
    }, "Unable to reconcile payment");

  const renewKyc = () =>
    runAction(async () => {
      const res = await api.post("/api/customer/kyc-verify");
      setBanner(`KYC verification completed (${res.data.alerts_resolved} missing-document alert resolved).`);
      await refreshData();
    }, "Unable to complete KYC renewal");

  const uploadDoc = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    runAction(async () => {
      const form = new FormData();
      form.append("file", file);
      const res = await api.post("/api/documents/upload", form);
      setBanner(`Uploaded "${res.data.original_filename || res.data.uploaded}" and indexed ${res.data.indexed_chunks} RAG chunks.`);
      await refreshData();
    }, "Document upload failed");
  };

  const resolveAlert = (alertId) =>
    runAction(async () => {
      await api.post(`/api/alerts/${alertId}/resolve`);
      await refreshData();
    }, "Unable to resolve alert");

  const runMonitoring = () =>
    runAction(async () => {
      const res = await api.post("/api/monitor/run");
      setBanner(`Periodic monitoring complete: ${res.data.loans_scanned} loans scanned, ${res.data.alerts_created} new alerts, ${res.data.reports_generated} PDFs generated.`);
      await refreshData();
    }, "Monitoring scan failed");

  const createLoan = async (payload) => {
    let created = false;
    await runAction(async () => {
      const res = await api.post("/api/loans", payload);
      setBanner(`New loan ${res.data.loan_id} (${res.data.loan_type}) created with EMI ₹${Number(res.data.current_emi).toLocaleString("en-IN")}/mo.`);
      await refreshData(res.data.loan_id);
      created = true;
    }, "Unable to create loan account");
    return created;
  };

  const downloadBlob = async (url, filename, mimeType) => {
    await runAction(async () => {
      const res = await api.get(url, { responseType: "blob" });
      const blobUrl = window.URL.createObjectURL(new Blob([res.data], { type: mimeType }));
      const link = document.createElement("a");
      link.href = blobUrl;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
    }, `Unable to download ${filename}`);
  };

  if (!user) {
    if (publicPage === "home") {
      return (
        <HomeView
          sysHealth={sysHealth}
          onNavigateAuth={(mode) => {
            setLoginError("");
            setPublicPage(mode);
          }}
        />
      );
    }
    return (
      <LoginView
        mode={publicPage}
        setMode={(m) => {
          setLoginError("");
          setPublicPage(m);
        }}
        email={email}
        setEmail={setEmail}
        password={password}
        setPassword={setPassword}
        fullName={fullName}
        setFullName={setFullName}
        loginError={loginError}
        onLogin={handleLogin}
        onSignup={handleSignup}
        onBackHome={() => {
          setLoginError("");
          setPublicPage("home");
        }}
      />
    );
  }

  const activeLoan = workspace?.loan;
  const openAlertsCount = alerts.filter((a) => !a.is_resolved).length;
  const pendingApprovalsCount = requests.filter((r) => r.bank_approval_status.startsWith("pending")).length;

  const navItems = [
    { id: "chat", label: "AI Servicing Chat", icon: <IconChat />, count: null },
    { id: "dashboard", label: "Loan, Ledger & Sim", icon: <IconDashboard />, count: loans.length },
    { id: "reports", label: "Health, Docs & Audit", icon: <IconFileText />, count: null },
    { id: "alerts", label: "Alerts & Monitor", icon: <IconBell />, count: openAlertsCount },
    { id: "approvals", label: "Consent & Approvals", icon: <IconShieldCheck />, count: pendingApprovalsCount },
  ];

  return (
    <div className="workspace">
      <aside className="sidebar" aria-label="Primary Navigation">
        <div>
          <div className="brand-box">
            <div className="brand-logo">S</div>
            <div>
              <div className="brand-title">Sparx Loan AI</div>
              <div className="brand-sub">Enterprise Servicing</div>
            </div>
          </div>

          <nav className="nav-list" role="tablist">
            {navItems.map((item) => (
              <button
                key={item.id}
                role="tab"
                aria-selected={tab === item.id}
                className={`side-btn ${tab === item.id ? "active" : ""}`}
                onClick={() => setTab(item.id)}
              >
                <span className="side-btn-left">
                  {item.icon}
                  <span>{item.label}</span>
                </span>
                {item.count !== null && item.count > 0 && <span className="count-pill">{item.count}</span>}
              </button>
            ))}
          </nav>
        </div>

        <div className="side-footer">
          <div className="user-chip">
            <div style={{ fontWeight: 700, color: "#fff" }}>{user.full_name}</div>
            <div style={{ color: "#94a3b8", fontSize: 11.5, marginTop: 2 }}>
              <span className="mono">{user.customer_id}</span> • {user.role.replace("_", " ")}
            </div>
            <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
              <StatusBadge value={user.kyc_status} />
              <span className="badge badge-info">Credit {user.credit_score}</span>
            </div>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "0 4px" }}>
            <span style={{ fontSize: 11.5, color: "#94a3b8" }}>
              <span className="status-dot" style={{ background: sysHealth?.ollama_available ? "#22c55e" : "#f59e0b" }} />
              {sysHealth?.ollama_available ? sysHealth.ollama_model : "Deterministic Engine"}
            </span>
            <button
              aria-label="Toggle color theme"
              className="pill-btn"
              style={{ padding: "4px 8px", fontSize: 11, background: "rgba(255,255,255,0.08)", color: "#e2e8f0", borderColor: "rgba(255,255,255,0.14)" }}
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
              title="Toggle Dark / Light Mode"
            >
              <IconSunMoon size={13} />
            </button>
          </div>

          <button className="btn btn-outline btn-sm" style={{ width: "100%", background: "transparent", color: "#e2e8f0", borderColor: "rgba(255,255,255,0.18)" }} onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div>
            <strong style={{ fontSize: 16, color: "var(--navy)" }}>
              {tab === "chat" && "AI Multi-Agent Servicing Assistant"}
              {tab === "dashboard" && "Loan Portfolio, Ledger & Prepayment Simulator"}
              {tab === "reports" && "Loan Health, Policy RAG & Audit Trail"}
              {tab === "alerts" && "Proactive Alerts & APScheduler Monitor"}
              {tab === "approvals" && "Dual-Authorization Consent & Bank Queue"}
            </strong>
            <div className="muted" style={{ fontSize: 12 }}>
              {activeLoan ? (
                <>
                  Active Account: <span className="mono">{activeLoan.loan_id}</span> ({activeLoan.loan_type}) • Status: <StatusBadge value={activeLoan.status} />
                </>
              ) : (
                "Select a loan account"
              )}
            </div>
          </div>

          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            {loans.length > 0 && (
              <select
                aria-label="Select loan account"
                value={selectedLoanId}
                onChange={(e) => handleSelectLoan(e.target.value)}
                style={{ width: "auto", minWidth: 225 }}
              >
                {loans.map((l) => (
                  <option key={l.loan_id} value={l.loan_id}>
                    {l.loan_id} — {l.loan_type} (₹{l.outstanding_balance.toLocaleString("en-IN")})
                  </option>
                ))}
              </select>
            )}
            {activeLoan && (
              <button
                className="btn btn-navy btn-sm"
                disabled={busyAction}
                onClick={() => downloadBlob(`/api/reports/${activeLoan.loan_id}/pdf`, `loan_health_${activeLoan.loan_id}.pdf`, "application/pdf")}
              >
                <IconDownload /> Export PDF
              </button>
            )}
          </div>
        </header>

        <main className="content">
          {errorBanner && (
            <div className="error-box" role="alert" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>{errorBanner}</span>
              <button className="btn btn-outline btn-sm" onClick={() => setErrorBanner("")}>Dismiss</button>
            </div>
          )}
          {banner && (
            <div className="toast">
              <span>{banner}</span>
              <button className="btn btn-outline btn-sm" onClick={() => setBanner("")}>Dismiss</button>
            </div>
          )}

          {tab === "chat" && (
            <ChatView
              user={user}
              chatHistory={chatHistory}
              latestTurn={latestTurn}
              query={query}
              setQuery={setQuery}
              sending={sending}
              busyAction={busyAction}
              chatEndRef={chatEndRef}
              onSendChat={sendChat}
              onClearChat={() => { setChatHistory([]); setLatestTurn(null); }}
              onGiveConsent={giveConsent}
              onDownloadPdf={(id) => downloadBlob(`/api/reports/${id}/pdf`, `loan_health_${id}.pdf`, "application/pdf")}
              onReconcile={reconcilePayment}
            />
          )}

          {tab === "dashboard" && (
            <DashboardView
              user={user}
              customers={customers}
              loans={loans}
              activeLoan={activeLoan}
              workspace={workspace}
              ledger={ledger}
              simExtra={simExtra}
              setSimExtra={setSimExtra}
              simLump={simLump}
              setSimLump={setSimLump}
              simResult={simResult}
              payAmount={payAmount}
              setPayAmount={setPayAmount}
              payMode={payMode}
              setPayMode={setPayMode}
              busyAction={busyAction}
              onSelectLoan={handleSelectLoan}
              onRunSimulation={runSimulation}
              onInitiatePayment={initiatePayment}
              onSandboxSettle={sandboxSettle}
              onReconcile={reconcilePayment}
              onDownloadCsv={(id) => downloadBlob(`/api/loans/${id}/schedule.csv`, `amortization_${id}.csv`, "text/csv")}
              onCreateLoan={createLoan}
            />
          )}

          {tab === "reports" && (
            <ReportsDocsView
              user={user}
              activeLoan={activeLoan}
              workspace={workspace}
              documents={documents}
              auditLogs={auditLogs}
              busyAction={busyAction}
              onDownloadPdf={(id) => downloadBlob(`/api/reports/${id}/pdf`, `loan_health_${id}.pdf`, "application/pdf")}
              onRenewKyc={renewKyc}
              onUploadDoc={uploadDoc}
            />
          )}

          {tab === "alerts" && (
            <AlertsView
              user={user}
              alerts={alerts}
              busyAction={busyAction}
              onRunMonitoring={runMonitoring}
              onResolveAlert={resolveAlert}
            />
          )}

          {tab === "approvals" && (
            <ApprovalsView
              user={user}
              requests={requests}
              busyAction={busyAction}
              onGiveConsent={giveConsent}
              onBankDecision={bankDecision}
            />
          )}
        </main>
      </div>
    </div>
  );
}
