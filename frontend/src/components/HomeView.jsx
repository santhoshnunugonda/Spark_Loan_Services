import React from "react";
import { SparxLogo, StatementCardsArtwork } from "./SparxBrandVisual";

const AGENTS = [
  {
    num: "01",
    name: "Orchestrator Agent",
    desc: "Classifies customer intent via local Ollama or deterministic rules and dispatches independent branches concurrently.",
  },
  {
    num: "02",
    name: "Customer & Loan Agent",
    desc: "Executes whitelisted SQL queries scoped strictly to authenticated ownership—never unchecked LLM SQL.",
  },
  {
    num: "03",
    name: "Payment & Policy Agent",
    desc: "Reconciles transactions and retrieves cited policy clauses with exact document, page, and clause references.",
  },
  {
    num: "04",
    name: "Servicing Engine",
    desc: "Runs Decimal financial calculators, enforces Clause 7.3 consent + bank approval, and exports ReportLab PDFs.",
  },
];

export function HomeView({ sysHealth, onNavigateAuth }) {
  return (
    <div className="home-shell">
      <header className="home-nav">
        <div className="home-nav-inner">
          <SparxLogo darkText />
          <nav className="home-links" aria-label="Landing Navigation">
            <a href="#agents">4-Agent Architecture</a>
            <a href="#capabilities">Capabilities</a>
          </nav>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <button className="btn btn-outline" onClick={() => onNavigateAuth("signin")}>
              Sign in
            </button>
            <button className="btn btn-emerald" onClick={() => onNavigateAuth("signup")}>
              Create account
            </button>
          </div>
        </div>
      </header>

      <section className="home-hero">
        <div className="home-hero-grid">
          <div>
            <div className="home-eyebrow">AUTONOMOUS LOAN SERVICING</div>
            <h1 className="home-headline">
              Your loan, <br />
              <span className="serif-italic">in focus.</span>
            </h1>
            <p className="home-sub">
              Review your balance, explore repayment options, run multi-agent diagnostics, and follow
              every servicing request with full policy evidence in one place.
            </p>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginTop: 26 }}>
              <button className="btn btn-emerald" style={{ padding: "12px 22px", fontSize: 14 }} onClick={() => onNavigateAuth("signin")}>
                Sign in to workspace
              </button>
              <button className="btn btn-outline" style={{ padding: "12px 22px", fontSize: 14 }} onClick={() => onNavigateAuth("signup")}>
                Create new account
              </button>
            </div>
            <div className="home-status-line">
              <span className="status-dot" style={{ background: sysHealth?.status === "ok" ? "#10b981" : "#f59e0b" }} />
              <span>
                API: {sysHealth?.status === "ok" ? "Online" : "Connecting"} • RAG:{" "}
                {sysHealth?.rag_backend || "ready"} • Ollama ({sysHealth?.ollama_model || "llama3:8b"}):{" "}
                {sysHealth?.ollama_available ? "Connected" : "Deterministic Engine Ready"}
              </span>
            </div>
          </div>

          <div className="home-emerald-showcase">
            <div className="home-showcase-top">
              <span className="pill-mint">Team Sparx • LangGraph</span>
              <span style={{ color: "rgba(218, 245, 232, 0.78)", fontSize: 12 }}>Clause 7.3 Guardrailed</span>
            </div>
            <StatementCardsArtwork />
            <div className="home-showcase-metrics">
              <div className="showcase-stat">
                <span>Ledger</span>
                <strong>Decimal Waterfall</strong>
              </div>
              <div className="showcase-stat">
                <span>Settlement</span>
                <strong>Idempotent + HMAC</strong>
              </div>
              <div className="showcase-stat">
                <span>Exports</span>
                <strong>PDF &amp; Schedule CSV</strong>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="agents" className="home-section">
        <div className="home-section-head">
          <div className="home-eyebrow">MULTI-AGENT ORCHESTRATION</div>
          <h2>Four specialized agents working in parallel.</h2>
        </div>
        <div className="home-agents-grid">
          {AGENTS.map((a) => (
            <div key={a.num} className="home-agent-card">
              <span className="agent-num mono">{a.num}</span>
              <h3>{a.name}</h3>
              <p className="muted">{a.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="capabilities" className="home-section" style={{ paddingTop: 10 }}>
        <div className="home-cta-band">
          <div>
            <h2 style={{ color: "#fff", margin: "0 0 6px" }}>Ready to manage or originate a loan?</h2>
            <p style={{ color: "rgba(218, 245, 232, 0.8)", margin: 0, fontSize: 14 }}>
              Sign in with a demo account or register a new customer profile in seconds.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button className="btn" style={{ background: "#a7efc1", color: "#0b2e2a" }} onClick={() => onNavigateAuth("signup")}>
              Sign up free
            </button>
            <button className="btn" style={{ background: "rgba(255,255,255,0.12)", color: "#fff", border: "1px solid rgba(255,255,255,0.22)" }} onClick={() => onNavigateAuth("signin")}>
              Sign in
            </button>
          </div>
        </div>
      </section>

      <footer className="home-footer">
        <span>Team Sparx / Autonomous Loan Servicing Workspace</span>
        <span>FastAPI • LangGraph • SQLAlchemy • React 18</span>
      </footer>
    </div>
  );
}
