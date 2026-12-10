# Autonomous Loan Servicing Agent

Orchestrated multi-agent loan servicing platform built by **Team Sparx** using **FastAPI**, **LangGraph**, **PostgreSQL / SQLAlchemy**, **Deterministic Lexical Policy RAG**, **ReportLab**, and **React 18 + Vite**.

> **Scope Note**: This repository is a synthetic-data demonstration and engineering build. It includes an idempotent payment-intent & settlement ledger model with sandbox/HMAC verification, and is configured for **$0/month free deployment** on Vercel Hobby + Neon Postgres Free Tier.

---

## Key Capabilities
- **4-Agent LangGraph Workflow** (`Orchestrator` → parallel `Customer & Loan` + `Payment & Policy` → `Servicing Agent` → `Audit & Persistence`)
- **Controlled SQL + Policy RAG**: Whitelisted SQL functions (`sql_tools.py`) paired with cited policy retrieval (`doc_name`, `page`, `clause`), DB-persisted policy uploads (`policy_documents`), and prompt-injection guards
- **Zero-Cost Deterministic AI Engine**: Works out of the box with zero paid LLM APIs (and optionally supports local Ollama when running on your machine)
- **Loan Origination**: Create new loans (`POST /api/loans` & UI **Add New Loan** form) with deterministic EMI calculation and initial schedule seeding
- **Decimal Waterfall Ledger & Idempotency**: `Idempotency-Key` protection on payment intents (`pending_settlement`), HMAC-SHA256 settlement verification, and `Decimal` Interest/Principal/Fee ledger allocation
- **Interactive Servicing UI**: AI Chat with live 4-agent pipeline trace, Prepayment Simulator + SVG Payoff Chart, CSV Amortization Export, Loan Health Gauge, in-memory ReportLab PDF downloads, daily Vercel Cron alerts (`GET /api/cron/monitor` with DB distributed lock), and Clause 7.3 Dual-Authorization Queue
- **Security Hardening**: PBKDF2-HMAC-SHA256 (`310,000` iterations + random salts + legacy login migration), strict production startup checks, explicit CORS allowlist, RBAC for Bank Officer endpoints, production hiding of demo credentials, and sliding-window login rate limiting

---

## Quick Launch (Local Windows)
Run the one-command launcher from the repository root:
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```
This starts the backend (`http://127.0.0.1:8000`), waits for `/health`, starts the Vite dev server (`http://localhost:5173`), and opens the app in your browser.

---

## Free Deployment on Vercel (\$0/month)
Configured via [vercel.json](vercel.json) using **Vercel Services** (`frontend` + `backend`) and **Vercel Cron Jobs**:

1. **Create a Private GitHub Repo** and push this project.
2. **Import into Vercel** (Hobby plan, \$0/month, personal non-commercial use).
3. **Add Free Neon Postgres** in Vercel Marketplace (`Storage` -> `Neon Postgres` Free Tier), which injects `DATABASE_URL`.
4. **Set Production Environment Variables** in Vercel Project Settings:
   - `APP_ENV=production`
   - `JWT_SECRET` (random string >= 32 chars)
   - `PAYMENT_WEBHOOK_SECRET` (random secret string)
   - `CRON_SECRET` (random secret string for daily `/api/cron/monitor`)
   - `CORS_ORIGINS=["https://your-project.vercel.app"]`
   - `SEED_DEMO_DATA=true` (optional: seeds synthetic demo accounts/loans on an empty database)
5. **Deploy**: Vercel serves the React app at `/` and FastAPI at `/api/*` and `/health` on the same origin.

---

## Testing & Build Verification
```powershell
# Compile check
.\backend\.venv\Scripts\python.exe -m compileall -q backend\app tests

# Run all automated tests
.\backend\.venv\Scripts\python.exe -m pytest tests/ -v

# Build React frontend for production
cd frontend
npm.cmd run build
```

See [PROJECT_INFO.txt](PROJECT_INFO.txt) and [docs/PHASE1_DESIGN.md](docs/PHASE1_DESIGN.md) for the module map, database schema, and architecture details.
