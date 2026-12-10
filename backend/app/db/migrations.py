from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Base, SchemaMigration

MIGRATIONS: list[tuple[str, str]] = [
    ("0001_initial_schema", "Create core customer, loan, schedule, payment, request, alert, and audit tables"),
    ("0002_ledger_idempotency_locks", "Add ledger_entries, idempotency_keys, scheduler_locks, and payment settlement columns"),
    ("0003_policy_documents", "Add database-backed policy_documents table for serverless RAG persistence"),
]


def run_migrations(target_engine: Engine) -> list[str]:
    """Ensure tables exist and apply forward-only versioned migrations idempotently."""
    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)

    # Upgrade pre-existing databases missing new Payment columns
    if "payments" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("payments")}
        with target_engine.begin() as conn:
            if "provider_ref" not in cols:
                conn.execute(text("ALTER TABLE payments ADD COLUMN provider_ref VARCHAR(64)"))
            if "settled_at" not in cols:
                conn.execute(text("ALTER TABLE payments ADD COLUMN settled_at TIMESTAMP"))

    applied_now: list[str] = []
    with Session(target_engine) as db:
        existing = {row.version for row in db.query(SchemaMigration).all()}
        for version, description in MIGRATIONS:
            if version not in existing:
                db.add(SchemaMigration(version=version, description=description))
                applied_now.append(version)
        if applied_now:
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
    return applied_now
