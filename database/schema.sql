-- Autonomous Loan Servicing Agent - PostgreSQL Database Schema
-- Compatible with PostgreSQL 15+ (and mapped cleanly in SQLAlchemy ORM)

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Customers & Bank Officers
CREATE TABLE IF NOT EXISTS customers (
    customer_id      VARCHAR(32) PRIMARY KEY,
    full_name        VARCHAR(150) NOT NULL,
    email            VARCHAR(150) UNIQUE NOT NULL,
    phone            VARCHAR(32) NOT NULL,
    password_hash    VARCHAR(255) NOT NULL,
    role             VARCHAR(24) NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'bank_officer')),
    kyc_status       VARCHAR(32) NOT NULL DEFAULT 'verified',
    credit_score     INTEGER NOT NULL DEFAULT 720,
    monthly_income   NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Loan Accounts
CREATE TABLE IF NOT EXISTS loans (
    loan_id                   VARCHAR(32) PRIMARY KEY,
    customer_id               VARCHAR(32) NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    loan_type                 VARCHAR(64) NOT NULL, -- e.g. Home Loan, Personal Loan, Auto Loan
    principal_amount          NUMERIC(14, 2) NOT NULL,
    interest_rate             NUMERIC(6, 3) NOT NULL, -- annual % e.g. 9.250
    previous_interest_rate    NUMERIC(6, 3),
    rate_type                 VARCHAR(24) NOT NULL DEFAULT 'floating' CHECK (rate_type IN ('fixed', 'floating')),
    tenure_months             INTEGER NOT NULL,
    remaining_tenure_months   INTEGER NOT NULL,
    current_emi               NUMERIC(12, 2) NOT NULL,
    previous_emi              NUMERIC(12, 2),
    emi_change_reason         TEXT,
    outstanding_balance       NUMERIC(14, 2) NOT NULL,
    next_due_date             DATE NOT NULL,
    deferments_used           INTEGER NOT NULL DEFAULT 0,
    missed_payments_count     INTEGER NOT NULL DEFAULT 0,
    status                    VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deferred', 'closed', 'delinquent')),
    disbursement_date         DATE NOT NULL,
    maturity_date             DATE NOT NULL,
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_loans_customer_id ON loans(customer_id);

-- 3. EMI Amortization / Repayment Schedule
CREATE TABLE IF NOT EXISTS emi_schedule (
    schedule_id          SERIAL PRIMARY KEY,
    loan_id              VARCHAR(32) NOT NULL REFERENCES loans(loan_id) ON DELETE CASCADE,
    installment_number   INTEGER NOT NULL,
    due_date             DATE NOT NULL,
    scheduled_emi        NUMERIC(12, 2) NOT NULL,
    principal_component  NUMERIC(12, 2) NOT NULL,
    interest_component   NUMERIC(12, 2) NOT NULL,
    status               VARCHAR(24) NOT NULL DEFAULT 'upcoming' CHECK (status IN ('paid', 'upcoming', 'overdue', 'deferred', 'adjusted')),
    UNIQUE (loan_id, installment_number)
);

CREATE INDEX IF NOT EXISTS idx_schedule_loan_due ON emi_schedule(loan_id, due_date);

-- 4. Payment & Transaction History
CREATE TABLE IF NOT EXISTS payments (
    payment_id       VARCHAR(32) PRIMARY KEY,
    loan_id          VARCHAR(32) NOT NULL REFERENCES loans(loan_id) ON DELETE CASCADE,
    customer_id      VARCHAR(32) NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    transaction_ref  VARCHAR(64) UNIQUE NOT NULL,
    provider_ref     VARCHAR(64),
    amount           NUMERIC(12, 2) NOT NULL,
    payment_date     TIMESTAMPTZ NOT NULL,
    settled_at       TIMESTAMPTZ,
    payment_mode     VARCHAR(32) NOT NULL, -- ACH, UPI, Wire, AutoDebit
    status           VARCHAR(24) NOT NULL CHECK (status IN ('initiated', 'pending_settlement', 'confirmed', 'pending', 'failed', 'reversed')),
    remarks          TEXT
);

CREATE INDEX IF NOT EXISTS idx_payments_loan_date ON payments(loan_id, payment_date DESC);

-- 4b. Double-Entry / Itemized Loan Ledger
CREATE TABLE IF NOT EXISTS ledger_entries (
    entry_id         VARCHAR(36) PRIMARY KEY,
    loan_id          VARCHAR(32) NOT NULL REFERENCES loans(loan_id) ON DELETE CASCADE,
    payment_id       VARCHAR(32) REFERENCES payments(payment_id) ON DELETE SET NULL,
    idempotency_key  VARCHAR(128),
    entry_type       VARCHAR(32) NOT NULL CHECK (entry_type IN ('payment_allocation', 'fee_charge', 'adjustment', 'reversal')),
    total_amount     NUMERIC(12, 2) NOT NULL,
    interest_applied NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    principal_applied NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    fee_applied      NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    balance_before   NUMERIC(14, 2) NOT NULL,
    balance_after    NUMERIC(14, 2) NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ledger_loan_created ON ledger_entries(loan_id, created_at DESC);

-- 4c. Idempotency Store for Financial Mutations
CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key  VARCHAR(128) PRIMARY KEY,
    endpoint         VARCHAR(128) NOT NULL,
    customer_id      VARCHAR(32) NOT NULL,
    request_hash     VARCHAR(64) NOT NULL,
    response_status  INTEGER NOT NULL,
    response_json    JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4d. Schema Migrations & Distributed Scheduler Lock
CREATE TABLE IF NOT EXISTS schema_migrations (
    version          VARCHAR(64) PRIMARY KEY,
    description      VARCHAR(255) NOT NULL,
    applied_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scheduler_locks (
    lock_name        VARCHAR(64) PRIMARY KEY,
    locked_by        VARCHAR(128) NOT NULL,
    expires_at       TIMESTAMPTZ NOT NULL
);

-- 5. Loan & Policy Documents Metadata (indexed in ChromaDB)
CREATE TABLE IF NOT EXISTS loan_documents (
    doc_id        VARCHAR(32) PRIMARY KEY,
    loan_id       VARCHAR(32) REFERENCES loans(loan_id) ON DELETE SET NULL,
    customer_id   VARCHAR(32) REFERENCES customers(customer_id) ON DELETE SET NULL,
    doc_name      VARCHAR(255) NOT NULL,
    doc_type      VARCHAR(48) NOT NULL, -- agreement, policy, addendum, kyc_notice
    file_path     TEXT NOT NULL,
    chunk_count   INTEGER NOT NULL DEFAULT 0,
    ingested_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Servicing Requests, Consent & Bank Approval Workflow
CREATE TABLE IF NOT EXISTS servicing_requests (
    request_id                VARCHAR(36) PRIMARY KEY,
    customer_id               VARCHAR(32) NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    loan_id                   VARCHAR(32) REFERENCES loans(loan_id) ON DELETE SET NULL,
    intent                    VARCHAR(64) NOT NULL,
    user_query                TEXT NOT NULL,
    customer_response         TEXT NOT NULL,
    bank_summary              TEXT NOT NULL,
    recommended_action        VARCHAR(128),
    requires_customer_consent BOOLEAN NOT NULL DEFAULT FALSE,
    customer_consented        BOOLEAN NOT NULL DEFAULT FALSE,
    requires_bank_approval    BOOLEAN NOT NULL DEFAULT FALSE,
    bank_approval_status      VARCHAR(32) NOT NULL DEFAULT 'not_required'
                              CHECK (bank_approval_status IN ('not_required', 'pending_consent', 'pending_bank', 'approved', 'rejected')),
    approved_by               VARCHAR(64),
    payload_json              JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_requests_customer ON servicing_requests(customer_id, created_at DESC);

-- 7. Periodic Monitoring & Proactive Alerts
CREATE TABLE IF NOT EXISTS alerts (
    alert_id         VARCHAR(36) PRIMARY KEY,
    customer_id      VARCHAR(32) NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    loan_id          VARCHAR(32) REFERENCES loans(loan_id) ON DELETE SET NULL,
    alert_type       VARCHAR(48) NOT NULL, -- upcoming_emi, payment_unconfirmed, unusual_repayment, missing_document, policy_issue
    severity         VARCHAR(16) NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'warning', 'critical')),
    title            VARCHAR(200) NOT NULL,
    message          TEXT NOT NULL,
    action_required  VARCHAR(128) NOT NULL,
    is_resolved      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_customer_resolved ON alerts(customer_id, is_resolved);

-- 8. Immutable Agent Audit Trail
CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id      VARCHAR(36) PRIMARY KEY,
    request_id    VARCHAR(36),
    customer_id   VARCHAR(32),
    loan_id       VARCHAR(32),
    agent_name    VARCHAR(64) NOT NULL,
    action        VARCHAR(128) NOT NULL,
    details_json  JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_request ON audit_logs(request_id, created_at);

